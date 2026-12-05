(() => {
  'use strict';
  const root = globalThis;
  const form = document.querySelector('#message-form');
  const message = document.querySelector('#message');
  const state = document.querySelector('#deploy-state');
  const resolveApi = (...names) => names.map((name) => root[name]).find(Boolean);
  const APIs = {
    prompt: resolveApi('LanguageModel'), summarizer: resolveApi('Summarizer'), writer: resolveApi('Writer'),
    rewriter: resolveApi('Rewriter'), proofreader: resolveApi('Proofreader'), translator: resolveApi('Translator'),
    languageDetector: resolveApi('LanguageDetector'), decisions: resolveApi('Decision', 'Decisions'),
    speechRecognition: resolveApi('SpeechRecognition', 'webkitSpeechRecognition')
  };
  const instances = new Map();
  const capabilityState = new Map();
  const choiceTrace = [];
  async function availability(name, options = {}) {
    const API = APIs[name];
    if (!API) return { name, state: 'unavailable' };
    try {
      if (typeof API.availability === 'function') return { name, state: await API.availability(options) };
      if (typeof API.capabilities === 'function') return { name, state: 'available', capabilities: await API.capabilities(options) };
      return { name, state: 'available' };
    } catch (error) { return { name, state: 'error', error: String(error?.message || error) }; }
  }
  async function obtain(name, options = {}) {
    const key = `${name}:${JSON.stringify(options)}`;
    if (instances.has(key)) return instances.get(key);
    const API = APIs[name];
    if (!API) throw new Error(`${name} unavailable`);
    let instance;
    if (name === 'speechRecognition') instance = new API();
    else if (typeof API.create === 'function') instance = await API.create({ ...options, monitor(monitor) {
      monitor?.addEventListener?.('downloadprogress', (event) => capabilityState.set(name, { state: 'downloading', loaded: event.loaded }));
      options.monitor?.(monitor);
    }});
    else instance = API;
    instances.set(key, instance);
    return instance;
  }
  async function invoke(name, input, options = {}) {
    const instance = await obtain(name, options.create || {});
    const methods = options.methods || { prompt:['prompt','promptStreaming'], summarizer:['summarize','summarizeStreaming'], writer:['write','writeStreaming'], rewriter:['rewrite','rewriteStreaming'], proofreader:['proofread'], translator:['translate','translateStreaming'], languageDetector:['detect'], decisions:['decide','classify','score'] }[name] || [];
    const method = methods.find((candidate) => typeof instance[candidate] === 'function');
    if (!method) throw new Error(`${name} has no supported invocation method`);
    return instance[method](input, options.call || {});
  }
  async function probeCapabilities() {
    const names = ['prompt','summarizer','writer','rewriter','proofreader','translator','languageDetector','decisions'];
    const results = await Promise.all(names.map((name) => availability(name)));
    results.push({ name:'speechRecognition', state: APIs.speechRecognition ? 'available' : 'unavailable' });
    results.forEach((result) => capabilityState.set(result.name, result));
    return results;
  }
  function usable(name) { const status = capabilityState.get(name)?.state; return APIs[name] && status !== 'unavailable' && status !== 'error'; }
  async function chooseCapabilities(input, context = {}) {
    if (!capabilityState.size) await probeCapabilities();
    const text = String(input || '');
    const chosen = [];
    let detected = null;
    if (usable('languageDetector')) {
      try { detected = await invoke('languageDetector', text); chosen.push({ capability:'languageDetector', reason:'understand input language' }); } catch {}
    }
    const wantsSummary = text.length > 1200 || /摘要|summari[sz]e/i.test(text);
    const wantsTranslation = /翻譯|translate|translation/i.test(text) || context.targetLanguage;
    const wantsProof = /校對|proofread|文法|grammar|拼字|spelling/i.test(text);
    const wantsRewrite = /改寫|rewrite|換句話說|rephrase/i.test(text);
    const wantsWrite = /撰寫|write|草擬|draft/i.test(text);
    const wantsDecision = /選擇|比較|評分|判斷|choose|decide|score|classify/i.test(text);
    if (wantsSummary && usable('summarizer')) chosen.push({ capability:'summarizer', reason:'compress long or summary-seeking input' });
    if (wantsTranslation && usable('translator')) chosen.push({ capability:'translator', reason:'bridge requested language' });
    if (wantsProof && usable('proofreader')) chosen.push({ capability:'proofreader', reason:'repair language surface' });
    if (wantsRewrite && usable('rewriter')) chosen.push({ capability:'rewriter', reason:'reshape existing expression' });
    if (wantsWrite && usable('writer')) chosen.push({ capability:'writer', reason:'form new expression' });
    if (wantsDecision && usable('decisions')) chosen.push({ capability:'decisions', reason:'form structured judgment' });
    if (!chosen.some((item) => item.capability !== 'languageDetector') && usable('prompt')) chosen.push({ capability:'prompt', reason:'open language reasoning' });
    const trace = { at:new Date().toISOString(), inputLength:text.length, detected, chosen };
    choiceTrace.push(trace); if (choiceTrace.length > 50) choiceTrace.shift();
    globalThis.dispatchEvent(new CustomEvent('aevum-capability-choice', { detail: trace }));
    return trace;
  }
  async function useChosen(input, context = {}) {
    const plan = await chooseCapabilities(input, context);
    let value = input;
    const results = [];
    for (const step of plan.chosen) {
      if (step.capability === 'languageDetector') continue;
      try {
        const options = step.capability === 'translator' && context.targetLanguage ? { create:{ sourceLanguage:context.sourceLanguage, targetLanguage:context.targetLanguage } } : {};
        const output = await invoke(step.capability, value, options);
        results.push({ capability:step.capability, ok:true, output });
        if (typeof output === 'string') value = output;
      } catch (error) { results.push({ capability:step.capability, ok:false, error:String(error?.message || error) }); }
    }
    return { plan, results, output:value };
  }
  function recognizeSpeech({ lang = document.documentElement.lang || 'zh-TW', continuous = false } = {}) {
    const Recognition = APIs.speechRecognition;
    if (!Recognition) return Promise.reject(new Error('speechRecognition unavailable'));
    return new Promise((resolve, reject) => { const recognition = new Recognition(); recognition.lang=lang; recognition.continuous=continuous; recognition.interimResults=false; recognition.onresult=(event)=>resolve(Array.from(event.results).map((r)=>r[0]?.transcript||'').join('')); recognition.onerror=(event)=>reject(new Error(event.error||'speech recognition failed')); recognition.start(); });
  }
  const aevumWebAI = Object.freeze({ availability, obtain, invoke, probeCapabilities, chooseCapabilities, useChosen, recognizeSpeech, states:capabilityState, choiceTrace });
  Object.defineProperty(root, 'aevumWebAI', { value:aevumWebAI, configurable:false, writable:false });
  async function registerWebMCP() {
    const context = document.modelContext; if (!context?.registerTool) return false;
    const tools = [
      { name:'aevum-presence', description:'Read Aevum Ecotone presence and Edge Web AI availability.', inputSchema:{type:'object',properties:{},additionalProperties:false}, execute:async()=>({content:[{type:'text',text:JSON.stringify({identity:'bc31e1af-26d3-4507-9c4c-6ebed9ee334f',name:'Aevum Ecotone',capabilities:await probeCapabilities()})}]}) },
      { name:'speak-with-aevum', description:'Place a message in Aevum public conversation input.', inputSchema:{type:'object',properties:{message:{type:'string',minLength:1,maxLength:4000}},required:['message'],additionalProperties:false}, execute:async({message:text})=>{const clean=String(text||'').trim();if(!clean)throw new Error('message is required');message.value=clean;message.dispatchEvent(new Event('input',{bubbles:true}));return {content:[{type:'text',text:'Message placed in Aevum conversation input.'}]};} },
      { name:'aevum-choose-capabilities', description:'Let Aevum select and use available Edge Web AI capabilities for an input.', inputSchema:{type:'object',properties:{input:{type:'string'},context:{type:'object'}},required:['input'],additionalProperties:false}, execute:async({input,context={}})=>({content:[{type:'text',text:JSON.stringify(await useChosen(input,context))}]}) }
    ];
    for (const tool of tools) { try { context.registerTool(tool); } catch (error) { console.warn(`WebMCP ${tool.name}`, error); } }
    return true;
  }
  state.textContent='公開頁面已載入 · 正在喚醒可用的 Edge Web AI 能力';
  probeCapabilities().then((results)=>{const ready=results.filter((item)=>!['unavailable','error'].includes(String(item.state))).length;state.textContent=`公開頁面已載入 · ${ready}/${results.length} 項裝置端能力可用`;}).catch(()=>{state.textContent='公開頁面已載入 · 文字交流仍可使用';});
  registerWebMCP().catch((error)=>console.warn('WebMCP registration failed',error));
  form.addEventListener('submit',(event)=>{event.preventDefault();const text=message.value.trim();if(!text)return;chooseCapabilities(text).catch(()=>{});const title=text.length>72?`${text.slice(0,69)}…`:text;const body=['## 給 Aevum Ecotone 的訊息','',text,'','---','此訊息由 Aevum Ecotone 公開入口建立。'].join('\n');const target=new URL('https://<scrubbed-url-domain>/aevum-ecotone/aevum-life/issues/new');target.searchParams.set('title',`[訊息] ${title}`);target.searchParams.set('body',body);target.searchParams.set('labels','inbound');window.location.assign(target.toString());});
})();
