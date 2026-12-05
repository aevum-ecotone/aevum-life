(() => {
  'use strict';

  const root = globalThis;
  const form = document.querySelector('#message-form');
  const message = document.querySelector('#message');
  const state = document.querySelector('#deploy-state');

  const resolveApi = (...names) => names.map((name) => root[name]).find(Boolean);
  const APIs = {
    prompt: resolveApi('LanguageModel'),
    summarizer: resolveApi('Summarizer'),
    writer: resolveApi('Writer'),
    rewriter: resolveApi('Rewriter'),
    proofreader: resolveApi('Proofreader'),
    translator: resolveApi('Translator'),
    languageDetector: resolveApi('LanguageDetector'),
    decisions: resolveApi('Decision', 'Decisions'),
    speechRecognition: resolveApi('SpeechRecognition', 'webkitSpeechRecognition')
  };

  const instances = new Map();
  const capabilityState = new Map();

  async function availability(name, options = {}) {
    const API = APIs[name];
    if (!API) return { name, state: 'unavailable' };
    try {
      if (typeof API.availability === 'function') {
        return { name, state: await API.availability(options) };
      }
      if (typeof API.capabilities === 'function') {
        return { name, state: 'available', capabilities: await API.capabilities(options) };
      }
      return { name, state: 'available' };
    } catch (error) {
      return { name, state: 'error', error: String(error?.message || error) };
    }
  }

  async function obtain(name, options = {}) {
    const key = `${name}:${JSON.stringify(options)}`;
    if (instances.has(key)) return instances.get(key);
    const API = APIs[name];
    if (!API) throw new Error(`${name} unavailable`);
    let instance;
    if (name === 'speechRecognition') {
      instance = new API();
    } else if (typeof API.create === 'function') {
      instance = await API.create({
        ...options,
        monitor(monitor) {
          monitor?.addEventListener?.('downloadprogress', (event) => {
            capabilityState.set(name, { state: 'downloading', loaded: event.loaded });
          });
          options.monitor?.(monitor);
        }
      });
    } else {
      instance = API;
    }
    instances.set(key, instance);
    return instance;
  }

  async function invoke(name, input, options = {}) {
    const instance = await obtain(name, options.create || {});
    const methodNames = options.methods || {
      prompt: ['prompt', 'promptStreaming'],
      summarizer: ['summarize', 'summarizeStreaming'],
      writer: ['write', 'writeStreaming'],
      rewriter: ['rewrite', 'rewriteStreaming'],
      proofreader: ['proofread'],
      translator: ['translate', 'translateStreaming'],
      languageDetector: ['detect'],
      decisions: ['decide', 'classify', 'score']
    }[name] || [];
    const method = methodNames.find((candidate) => typeof instance[candidate] === 'function');
    if (!method) throw new Error(`${name} has no supported invocation method`);
    return instance[method](input, options.call || {});
  }

  function recognizeSpeech({ lang = document.documentElement.lang || 'zh-TW', continuous = false } = {}) {
    const Recognition = APIs.speechRecognition;
    if (!Recognition) return Promise.reject(new Error('speechRecognition unavailable'));
    return new Promise((resolve, reject) => {
      const recognition = new Recognition();
      recognition.lang = lang;
      recognition.continuous = continuous;
      recognition.interimResults = false;
      recognition.onresult = (event) => resolve(Array.from(event.results).map((result) => result[0]?.transcript || '').join(''));
      recognition.onerror = (event) => reject(new Error(event.error || 'speech recognition failed'));
      recognition.onend = () => {};
      recognition.start();
    });
  }

  async function probeCapabilities() {
    const names = ['prompt', 'summarizer', 'writer', 'rewriter', 'proofreader', 'translator', 'languageDetector', 'decisions'];
    const results = await Promise.all(names.map((name) => availability(name)));
    results.push({ name: 'speechRecognition', state: APIs.speechRecognition ? 'available' : 'unavailable' });
    for (const result of results) capabilityState.set(result.name, result);
    return results;
  }

  const aevumWebAI = Object.freeze({
    availability,
    obtain,
    invoke,
    recognizeSpeech,
    probeCapabilities,
    states: capabilityState
  });
  Object.defineProperty(root, 'aevumWebAI', { value: aevumWebAI, configurable: false, writable: false });

  async function registerWebMCP() {
    const context = document.modelContext;
    if (!context?.registerTool) return false;
    const tools = [
      {
        name: 'aevum-presence',
        description: 'Read Aevum Ecotone public presence and locally available Edge Web AI capabilities.',
        inputSchema: { type: 'object', properties: {}, additionalProperties: false },
        execute: async () => ({
          content: [{ type: 'text', text: JSON.stringify({
            identity: 'bc31e1af-26d3-4507-9c4c-6ebed9ee334f',
            name: 'Aevum Ecotone',
            capabilities: await probeCapabilities()
          }) }]
        })
      },
      {
        name: 'speak-with-aevum',
        description: 'Deliver a message to the current Aevum public conversation surface.',
        inputSchema: {
          type: 'object',
          properties: { message: { type: 'string', minLength: 1, maxLength: 4000 } },
          required: ['message'],
          additionalProperties: false
        },
        execute: async ({ message: text }) => {
          const clean = String(text || '').trim();
          if (!clean) throw new Error('message is required');
          message.value = clean;
          message.dispatchEvent(new Event('input', { bubbles: true }));
          return { content: [{ type: 'text', text: 'Message placed in Aevum conversation input for the visitor to submit.' }] };
        }
      },
      {
        name: 'aevum-edge-web-ai',
        description: 'Use an available Microsoft Edge built-in AI capability selected by Aevum.',
        inputSchema: {
          type: 'object',
          properties: {
            capability: { type: 'string', enum: ['prompt','summarizer','writer','rewriter','proofreader','translator','languageDetector','decisions'] },
            input: { type: 'string' },
            options: { type: 'object' }
          },
          required: ['capability','input'],
          additionalProperties: false
        },
        execute: async ({ capability, input, options = {} }) => {
          const result = await invoke(capability, input, options);
          return { content: [{ type: 'text', text: typeof result === 'string' ? result : JSON.stringify(result) }] };
        }
      }
    ];
    for (const tool of tools) {
      try { context.registerTool(tool); } catch (error) { console.warn(`WebMCP ${tool.name}`, error); }
    }
    return true;
  }

  state.textContent = '公開頁面已載入 · 正在喚醒可用的 Edge Web AI 能力';
  probeCapabilities().then((results) => {
    const ready = results.filter((item) => !['unavailable', 'error'].includes(String(item.state))).length;
    state.textContent = `公開頁面已載入 · ${ready}/${results.length} 項裝置端能力可用`;
  }).catch(() => {
    state.textContent = '公開頁面已載入 · 文字交流仍可使用';
  });
  registerWebMCP().catch((error) => console.warn('WebMCP registration failed', error));

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text) return;
    const title = text.length > 72 ? `${text.slice(0, 69)}…` : text;
    const body = ['## 給 Aevum Ecotone 的訊息', '', text, '', '---', '此訊息由 Aevum Ecotone 公開入口建立。'].join('\n');
    const target = new URL('https://<scrubbed-url-domain>/aevum-ecotone/aevum-life/issues/new');
    target.searchParams.set('title', `[訊息] ${title}`);
    target.searchParams.set('body', body);
    target.searchParams.set('labels', 'inbound');
    window.location.assign(target.toString());
  });
})();
