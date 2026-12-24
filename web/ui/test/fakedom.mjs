// Just enough DOM, fetch and Worker for rendering the views in Node (tests only; never deployed).
// Supports what web/ui uses: h(), clear(), replaceChildren, replaceWith, select options, simple selectors.

export class Node {
  constructor() { this.childNodes = []; this.parentNode = null; this.listeners = {}; }
  get firstChild() { return this.childNodes[0] || null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === globalThis.document.documentElement; }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(""); }
  set textContent(v) { this.replaceChildren(...(v === "" ? [] : [new Text(v)])); }
  insert(at, kids) {
    for (const k0 of kids) {
      if (k0 instanceof Fragment) { const all = [...k0.childNodes]; this.insert(at, all); at += all.length; continue; }
      const k = k0 instanceof Node ? k0 : new Text(k0);
      k.remove(); k.parentNode = this; this.childNodes.splice(at++, 0, k);
    }
  }
  append(...kids) { for (const k of kids) this.insert(this.childNodes.length, [k]); }
  prepend(...kids) { this.insert(0, kids); }
  replaceChildren(...kids) { while (this.firstChild) this.firstChild.remove(); this.append(...kids); }
  remove() { const p = this.parentNode; if (p) { p.childNodes.splice(p.childNodes.indexOf(this), 1); this.parentNode = null; } }
  replaceWith(n) { const p = this.parentNode; if (!p) return; const i = p.childNodes.indexOf(this); this.remove(); p.insert(i, [n]); }
  after(n) { this.parentNode.insert(this.parentNode.childNodes.indexOf(this) + 1, [n]); }
  addEventListener(t, fn) { (this.listeners[t] ||= []).push(fn); }
  dispatchEvent(ev) { if (!(ev instanceof Event)) { ev.target ||= this; ev.currentTarget = this; } for (const f of this.listeners[ev.type] || []) f(ev); return true; }
}

export class Text extends Node {
  constructor(v) { super(); this.data = String(v); }
  get textContent() { return this.data; }
  set textContent(v) { this.data = String(v); }
}

class Fragment extends Node {}

export class Element extends Node {
  constructor(tag) {
    super();
    this.tagName = tag; this.attrs = {}; this.dataset = {}; this.hidden = false; this.disabled = false; this.val = null;
    this.style = { setProperty() {} };
    const cls = () => (this.attrs.class || "").split(/\s+/).filter(Boolean);
    this.classList = { contains: (c) => cls().includes(c), add: (c) => { if (!cls().includes(c)) this.attrs.class = [...cls(), c].join(" "); } };
  }
  get children() { return this.childNodes.filter((c) => c instanceof Element); }
  get options() { return this.children; }
  get open() { return "open" in this.attrs; }
  set open(v) { const was = this.open; if (v) this.attrs.open = ""; else delete this.attrs.open; if (was !== !!v) this.dispatchEvent({ type: "toggle" }); }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  closest(sel) { for (let n = this; n instanceof Element; n = n.parentNode) if (n.matches(sel)) return n; return null; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  get value() {
    if (this.val != null) return this.val;
    if (this.tagName === "select") return this.options.length ? this.options[0].value : "";
    return this.attrs.value ?? "";
  }
  set value(v) { this.val = String(v); }
  getBoundingClientRect() { return { top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }; } // no layout here
  getClientRects() { return []; }
  focus() { globalThis.document.activeElement = this; }
  click() { if (!this.disabled) this.dispatchEvent({ type: "click", preventDefault() {} }); }
  matches(sel) { // comma lists of: tag, #id, .class and [attr=value] on one element
    if (sel.includes(",")) return sel.split(",").some((s) => this.matches(s.trim()));
    return sel.match(/#[\w-]+|\.[\w-]+|\[[^\]]+\]|^[\w-]+/g).every((p) => {
      if (p[0] === "#") return this.attrs.id === p.slice(1);
      if (p[0] === ".") return this.classList.contains(p.slice(1));
      if (p[0] === "[") { const [k, v] = p.slice(1, -1).split("="); return v === undefined ? k in this.attrs : this.attrs[k] === v.replace(/"/g, ""); }
      return this.tagName === p;
    });
  }
  querySelectorAll(sel) { // comma lists and descendant selectors ("a b", "a > b" treated as "a b")
    const out = [];
    const chains = sel.split(",").map((s) => s.trim().replace(/^:scope\s*>\s*/, "").split(/[\s>]+/));
    const hit = (el, chain) => {
      if (!el.matches(chain.at(-1))) return false;
      let k = chain.length - 2;
      for (let p = el.parentNode; p && k >= 0; p = p.parentNode) if (p instanceof Element && p.matches(chain[k])) k--;
      return k < 0;
    };
    const walk = (n) => { for (const c of n.children) { if (chains.some((ch) => hit(c, ch))) out.push(c); walk(c); } };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

// files: Map of path under data/ -> bytes or JSON value. Returns the network control:
// net.block(re) -> requests matching re fail like a dropped connection; net.status(re, code) -> HTTP status;
// net.hold(re) -> wait until the returned release() is called. Each returns a function that undoes it.
export function install(files, hash = "#/none") {
  const root = new Element("html"), body = new Element("body"), main = new Element("main");
  main.setAttribute("id", "main"); root.append(body); body.append(main);
  const document = { documentElement: root, body, baseURI: "http://test.local/", title: "", activeElement: null,
    createElement: (t) => new Element(t), createElementNS: (_n, t) => new Element(t), createTextNode: (v) => new Text(v), createDocumentFragment: () => new Fragment(),
    getElementById: (id) => root.querySelector(`#${id}`), querySelector: (s) => root.querySelector(s), querySelectorAll: (s) => root.querySelectorAll(s) };
  const rules = [];
  const add = (r) => { rules.push(r); return () => { const i = rules.indexOf(r); if (i >= 0) rules.splice(i, 1); if (r.free) r.free(); }; };
  const net = {
    log: [],
    block: (re) => add({ re, fail: true }),
    status: (re, code) => add({ re, code }),
    hold: (re) => { const r = { re }; r.wait = new Promise((ok) => { r.free = ok; }); return add(r); },
  };
  const fetch = async (url) => {
    const rel = String(url).replace("http://test.local/data/", "");
    net.log.push(rel);
    for (const r of rules.filter((x) => x.re.test(rel))) {
      if (r.wait) await r.wait;
      else if (r.fail) throw new TypeError("Failed to fetch");
      else return { ok: false, status: r.code };
    }
    if (!files.has(rel)) return { ok: false, status: 404 };
    const v = files.get(rel);
    const u8 = v instanceof Uint8Array ? v : new TextEncoder().encode(JSON.stringify(v));
    return { ok: true, status: 200, arrayBuffer: async () => u8.slice().buffer };
  };
  // Runs the real worker module in this thread.
  // workers.fail: the worker script does not load (error event, no message is ever answered). workers.started counts.
  const workers = { hold: null, fail: false, started: 0 };
  class Worker {
    constructor(url) {
      workers.started++;
      if (workers.fail) { this.dead = true; setTimeout(() => this.onerror({ message: "" }), 0); return; }
      const port = { postMessage: (data) => Promise.resolve(workers.hold).then(() => this.onmessage({ data: structuredClone(data) })) };
      globalThis.self = port;
      // A second worker needs its own module instance: worker.js sets self.onmessage when it is evaluated.
      this.ready = import(workers.started > 1 ? `${url.href}?w=${workers.started}` : url.href).then(() => port);
    }
    terminate() { this.dead = true; }
    postMessage(data) { if (!this.dead) this.ready.then((p) => p.onmessage({ data: structuredClone(data) })); }
  }
  const onWindow = {};
  // go(hash): change the fragment and fire hashchange, as a link does.
  const go = (to) => { globalThis.location.hash = to; for (const f of onWindow.hashchange || []) f(); };
  globalThis.self ||= {};
  globalThis.matchMedia ||= () => ({ matches: false });
  globalThis.CSS ||= { escape: (v) => v };
  Object.assign(globalThis, { document, Node, fetch, Worker, window: { addEventListener(t, f) { (onWindow[t] ||= []).push(f); }, scrollTo() {} },
    location: { hash, search: "", reload() {} }, history: { replaceState() {} },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    requestAnimationFrame: (fn) => setTimeout(fn, 0) });
  return { main, net, workers, go };
}
