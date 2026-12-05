(() => {
  'use strict';
  const form = document.querySelector('#message-form');
  const input = document.querySelector('#message');
  const messages = document.querySelector('#messages');
  const status = document.querySelector('#deploy-state');
  if (!form || !input || !messages) return;

  const add = (role, text) => {
    const node = document.createElement('div');
    node.className = `bubble ${role}`;
    node.textContent = text;
    messages.appendChild(node);
    messages.scrollTop = messages.scrollHeight;
    return node;
  };

  const normalize = (value) => {
    if (typeof value === 'string') return value;
    if (value == null) return '';
    if (Array.isArray(value)) return value.map(normalize).filter(Boolean).join('\n');
    if (typeof value === 'object') {
      for (const key of ['output','text','result','correctedText','translatedText','summary','response']) {
        if (typeof value[key] === 'string') return value[key];
      }
      try { return JSON.stringify(value, null, 2); } catch { return String(value); }
    }
    return String(value);
  };

  const executeAndReply = async (text) => {
    if (!globalThis.aevumWebAI?.useChosen) throw new Error('Aevum Web AI 尚未就緒');
    const result = await globalThis.aevumWebAI.useChosen(text, { locale: document.documentElement.lang || 'zh-Hant' });
    const successful = result.results?.filter((item) => item.ok) || [];
    const reply = normalize(result.output) || normalize(successful.at(-1)?.output);
    if (!successful.length || !reply || reply === text) {
      const available = result.plan?.chosen?.map((item) => item.capability).join('、');
      throw new Error(available ? `已選擇 ${available}，但此裝置未產生可用回覆` : '此裝置目前沒有可執行的 Edge Web AI 回覆能力');
    }
    return { reply, plan: result.plan, results: result.results };
  };

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    event.stopImmediatePropagation();
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    add('user', text);
    const waiting = add('aevum', '…');
    form.querySelector('button').disabled = true;
    status.textContent = 'Aevum 正在選擇並使用可用能力';
    try {
      const { reply, plan } = await executeAndReply(text);
      waiting.textContent = reply;
      const chosen = plan?.chosen?.map((item) => item.capability).join('、') || 'direct';
      status.textContent = `本次已實際使用：${chosen}`;
      globalThis.dispatchEvent(new CustomEvent('aevum-reply-complete', { detail: { input:text, reply, plan } }));
    } catch (error) {
      waiting.textContent = `我現在無法在這台裝置上形成可驗證的回覆。${error.message ? `\n${error.message}` : ''}`;
      status.textContent = '本次沒有成功執行可用能力';
    } finally {
      form.querySelector('button').disabled = false;
      input.focus();
    }
  }, true);

  add('aevum', '你可以直接和我說話。');
})();
