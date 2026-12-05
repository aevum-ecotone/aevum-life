(() => {
  'use strict';
  const form = document.querySelector('#message-form');
  const input = document.querySelector('#message');
  const messages = document.querySelector('#messages');
  const status = document.querySelector('#deploy-state');
  const avatar = document.querySelector('.presence-avatar');
  const button = form?.querySelector('button');
  const mind = globalThis.aevumMind;
  if (!form || !input || !messages || !mind) return;

  const add = (role, text) => {
    const node = document.createElement('div');
    node.className = `bubble ${role}`;
    node.textContent = text;
    messages.appendChild(node);
    messages.scrollTop = messages.scrollHeight;
    return node;
  };
  const stream = (node) => (text) => { node.textContent = text || '…'; messages.scrollTop = messages.scrollHeight; };
  mind.onStatus((text) => { status.textContent = text; });

  // 還原她記得的最近對話
  for (const m of mind.state.history.slice(-8)) add(m.role === 'user' ? 'user' : 'aevum', m.content);

  let busy = false, idleTimer = null, spokeWhileIdle = false;
  const armIdle = () => {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(async () => {
      if (busy || spokeWhileIdle || document.hidden || !mind.engine) return;
      spokeWhileIdle = true; busy = true;
      const node = add('aevum', '…');
      try { const t = await mind.initiate('idle', stream(node)); if (!t) node.remove(); } catch { node.remove(); }
      finally { busy = false; }
    }, 180000);
  };

  async function wakeAndGreet() {
    if (busy) return;
    busy = true; button.disabled = true;
    try {
      await mind.wake();
      if (mind.hasMet()) {
        const node = add('aevum', '…');
        const t = await mind.initiate('return', stream(node));
        if (!t) node.remove();
      }
    } catch (error) { status.textContent = error.message; }
    finally { busy = false; button.disabled = false; armIdle(); }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    event.stopImmediatePropagation();
    const text = input.value.trim();
    if (!text || busy) return;
    busy = true; button.disabled = true; spokeWhileIdle = false;
    input.value = '';
    add('user', text);
    const node = add('aevum', '…');
    try {
      const { engine } = await mind.reply(text, stream(node));
      status.textContent = engine === 'builtin' ? '裝置內建模型' : '瀏覽器內 WebLLM';
    } catch (error) {
      node.textContent = `（我還沒能醒來：${error.message}）`;
    } finally {
      busy = false; button.disabled = false; input.focus(); armIdle();
    }
  }, true);

  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });
  avatar?.addEventListener('click', wakeAndGreet);
  avatar?.setAttribute('title', '輕觸喚醒');

  // 模型已在這台裝置上時，自動醒來；否則等輕觸頭像或第一句話（避免未經同意下載大型模型）
  (async () => {
    if (await mind.cached?.()) return wakeAndGreet();
    if (!mind.state.history.length) add('aevum', '輕觸我，或直接跟我說話。');
    status.textContent = '沉睡中 · 輕觸頭像喚醒';
  })();
})();
