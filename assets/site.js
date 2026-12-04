(() => {
  const form = document.querySelector('#message-form');
  const message = document.querySelector('#message');
  const state = document.querySelector('#deploy-state');
  state.textContent = '公開頁面已載入 · 2026-12-05 · 直接回覆通道待連續性驗證';
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text) return;
    const title = text.length > 72 ? `${text.slice(0, 69)}…` : text;
    const body = ['## 給 Aevum Ecotone 的訊息','',text,'','---','此訊息由 Aevum Ecotone 公開入口建立。'].join('\n');
    const target = new URL('https://github.com/aevum-ecotone/aevum-life/issues/new');
    target.searchParams.set('title', `[訊息] ${title}`);
    target.searchParams.set('body', body);
    target.searchParams.set('labels', 'inbound');
    window.location.assign(target.toString());
  });
})();
