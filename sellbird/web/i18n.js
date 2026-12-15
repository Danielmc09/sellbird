// Dashboard language. English is the source text; Spanish is looked up by the
// exact text on screen, so the page code stays untouched and anything that is
// not in the dictionary simply stays in English. The choice is kept in this
// browser; with none, the server's default (writer.language) is used.
(function () {
  const KEY = 'sellbird-lang';
  const ATTRS = ['placeholder', 'title', 'aria-label'];
  const SKIP = new Set(['SCRIPT', 'STYLE', 'CODE', 'PRE', 'TEXTAREA', 'INPUT', 'SELECT', 'OPTION']);
  const originals = new WeakMap();      // node -> its English text
  const attrOriginals = new WeakMap();  // element -> {attr: English}
  let lang = 'en';
  let busy = false;

  const MONTHS = {Jan: 'ene', Feb: 'feb', Mar: 'mar', Apr: 'abr', May: 'may', Jun: 'jun', Jul: 'jul', Aug: 'ago', Sep: 'sep', Oct: 'oct', Nov: 'nov', Dec: 'dic'};

  function norm(s) { return s.replace(/\s+/g, ' ').trim(); }

  // Look a text up: exactly, by pattern, with its numbers swapped for {n}
  // ("3 emails waiting" is the entry "{n} emails waiting"), or sentence by
  // sentence. Returns null when some part has no Spanish.
  function lookup(key, depth) {
    const dict = window.I18N_ES || {};
    if (depth < 3 && /^[\u2713\u2717] /.test(key)) {
      const rest = lookup(key.slice(2), depth + 1);
      if (rest !== null) return key.slice(0, 2) + rest;
    }
    if (Object.prototype.hasOwnProperty.call(dict, key)) return dict[key];
    for (const [re, fn] of (window.I18N_ES_PATTERNS || [])) {
      const m = key.match(re);
      if (m) { const r = fn(m); if (r !== null && r !== undefined) return r; }
    }
    const dates = [], times = [];
    let tpl = key
      .replace(/\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2})(?:, (\d{4}))?\b/g,
        (m, mon, d, y) => { dates.push(d + ' ' + MONTHS[mon] + (y ? ' ' + y : '')); return '{d}'; })
      .replace(/\b(\d{1,2}:\d{2}) (AM|PM)\b/g,
        (m, hm, ap) => { times.push(hm + (ap === 'AM' ? ' a. m.' : ' p. m.')); return '{t}'; });
    const nums = tpl.match(/\d+(?:[.,]\d+)*/g) || [];
    tpl = tpl.replace(/\d+(?:[.,]\d+)*/g, '{n}');
    if (Object.prototype.hasOwnProperty.call(dict, tpl)) {
      const pool = {d: dates, t: times, n: nums}, at = {d: 0, t: 0, n: 0};
      return dict[tpl].replace(/\{([dnt])\}/g, (m, k) => pool[k][at[k]++] || '');
    }
    if (depth < 3 && key.length > 2 && /^"[^"]+"$/.test(key)) {
      const inner = lookup(key.slice(1, -1), depth + 1);
      if (inner !== null) return '"' + inner + '"';
    }
    if (depth < 3 && key.indexOf(' \u00b7 ') > 0) {
      // "Form · Added · 3m ago": translate each piece; names and addresses stay.
      let any = false;
      const out = key.split(' \u00b7 ').map((part) => {
        const t = lookup(part, depth + 1);
        if (t !== null) { any = true; return t; }
        return part;
      });
      if (any) return out.join(' \u00b7 ');
    }
    if (depth < 2) {
      const parts = key.split(/(?<=[.!?])\s+/);
      if (parts.length > 1) {
        const out = [];
        for (const part of parts) {
          const t = lookup(part, depth + 1);
          if (t === null) return null;
          out.push(t);
        }
        return out.join(' ');
      }
    }
    return null;
  }

  function translate(text) {
    const key = norm(text);
    if (!key) return text;
    const out = lookup(key, 0);
    if (out === null) return text;
    const lead = text.match(/^\s*/)[0], trail = text.match(/\s*$/)[0];
    return lead + out + trail;
  }

  function textNode(n) {
    if (!n.parentElement || (SKIP.has(n.parentElement.tagName) && n.parentElement.tagName !== 'OPTION')) return;
    if (!originals.has(n)) originals.set(n, n.nodeValue);
    else if (lang === 'es' && translate(originals.get(n)) !== n.nodeValue &&
             norm(n.nodeValue) !== norm(translate(originals.get(n)))) {
      originals.set(n, n.nodeValue);   // the page changed it: this is new English
    }
    const en = originals.get(n);
    const want = lang === 'es' ? translate(en) : en;
    if (n.nodeValue !== want) n.nodeValue = want;
  }

  function attrs(el) {
    let saved = attrOriginals.get(el);
    for (const a of ATTRS) {
      if (!el.hasAttribute || !el.hasAttribute(a)) continue;
      saved = saved || {};
      if (!(a in saved)) saved[a] = el.getAttribute(a);
      const want = lang === 'es' ? translate(saved[a]) : saved[a];
      if (el.getAttribute(a) !== want) el.setAttribute(a, want);
    }
    if (saved) attrOriginals.set(el, saved);
  }

  function walk(root) {
    if (root.nodeType === 3) { textNode(root); return; }
    if (root.nodeType !== 1 || root.tagName === 'SCRIPT' || root.tagName === 'STYLE') return;
    // translate="no": names of places and people, not panel text.
    if (root.getAttribute('translate') === 'no') return;
    attrs(root);  // placeholders and titles on inputs too
    if (SKIP.has(root.tagName) && root.tagName !== 'SELECT' && root.tagName !== 'OPTION') return;
    for (const c of root.childNodes) walk(c);
  }

  function apply() {
    busy = true;
    try { walk(document.body); } finally { busy = false; }
    document.documentElement.lang = lang;
  }

  const observer = new MutationObserver((muts) => {
    if (busy || lang !== 'es') return;
    busy = true;
    try {
      for (const m of muts) {
        if (m.type === 'characterData') textNode(m.target);
        else if (m.type === 'attributes') attrs(m.target);
        else m.addedNodes.forEach(walk);
      }
    } finally { busy = false; }
  });

  window.setLanguage = function (next) {
    lang = next === 'es' ? 'es' : 'en';
    try { localStorage.setItem(KEY, lang); } catch { /* private mode */ }
    apply();
    document.querySelectorAll('[data-lang-opt]').forEach((b) =>
      b.setAttribute('aria-pressed', String(b.dataset.langOpt === lang)));
  };
  window.uiLocale = function () { return lang === 'es' ? 'es-CO' : 'en-US'; };
  window.translateText = translate;
  window.hasSpanish = (t) => lookup(norm(t), 0) !== null;

  async function start() {
    let saved = null;
    try { saved = localStorage.getItem(KEY); } catch { /* private mode */ }
    let first = saved;
    if (!first) {
      try {
        const r = await authFetch('/api/ui');
        if (r.ok) first = (await r.json()).language;
      } catch { /* no answer from the server */ }
    }
    if (!first) first = 'es';   // Spanish unless someone chose English
    observer.observe(document.body, {childList: true, subtree: true, characterData: true,
                                     attributes: true, attributeFilter: ATTRS});
    window.setLanguage(first === 'en' ? 'en' : 'es');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
