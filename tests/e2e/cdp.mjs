// Minimal Chrome DevTools Protocol client for 09's e2e checks. Node 24, no packages.
// Launches the installed Google Chrome headless with a throwaway profile, connects over the browser
// WebSocket and opens isolated browser contexts (each has its own empty HTTP cache).
// Every page and every auto-attached worker session is logged: requests, console, exceptions.

import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

export const CHROME = process.env.CHROME_BIN || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

export async function launch({ profileRoot } = {}) {
  const dir = mkdtempSync(join(profileRoot || tmpdir(), "sf09-chrome-"));
  const args = [
    "--headless", "--remote-debugging-port=0", `--user-data-dir=${dir}`,
    "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
    "--disable-background-networking", "--disable-component-update", "--disable-default-apps",
    "--metrics-recording-only", "--mute-audio",
    // P2B: extra flags, e.g. SF_CHROME_ARGS="--ignore-certificate-errors" for a local self-signed HTTP/2 server.
    ...(process.env.SF_CHROME_ARGS || "").split(" ").filter(Boolean), "about:blank",
  ];
  const proc = spawn(CHROME, args, { stdio: ["ignore", "ignore", "pipe"] });
  let stderr = "";
  proc.stderr.on("data", (d) => { stderr += d; });
  const portFile = join(dir, "DevToolsActivePort");
  for (let i = 0; i < 200 && !existsSync(portFile); i++) await sleep(50);
  if (!existsSync(portFile)) { proc.kill(); throw new Error(`Chrome did not start: ${stderr.slice(0, 500)}`); }
  const [port, path] = readFileSync(portFile, "utf8").trim().split("\n");
  const ws = new WebSocket(`ws://127.0.0.1:${port}${path}`);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  const b = new Browser(ws, proc, dir);
  b.version = await b.send("Browser.getVersion");
  return b;
}

class Browser {
  constructor(ws, proc, dir) {
    this.ws = ws; this.proc = proc; this.dir = dir;
    this.id = 0; this.pending = new Map(); this.listeners = [];
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(Object.assign(new Error(`${msg.error.message} (${msg.error.code})`), { cdp: msg.error }));
        else resolve(msg.result);
      } else if (msg.method) {
        for (const l of this.listeners) l(msg);
      }
    };
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify(msg));
    });
  }
  on(fn) { this.listeners.push(fn); return () => { this.listeners = this.listeners.filter((x) => x !== fn); }; }

  async newContext(opts) {
    const { browserContextId } = await this.send("Target.createBrowserContext", { disposeOnDetach: true });
    const ctx = new Context(this, browserContextId, opts);
    await ctx.open();
    return ctx;
  }

  async close() {
    try { await this.send("Browser.close"); } catch { /* already gone */ }
    await sleep(300);
    try { this.proc.kill(); } catch { /* ignore */ }
    try { rmSync(this.dir, { recursive: true, force: true }); } catch { /* ignore */ }
  }
}

// One isolated context with one page. opts: { network: {latency, downloadThroughput, uploadThroughput} | null,
// cpu: number | 1, cacheDisabled: bool }
export class Context {
  constructor(browser, id, opts = {}) {
    this.b = browser; this.id = id; this.opts = opts;
    this.sessions = new Map(); // sessionId -> {type, url}
    this.requests = new Map(); // requestId -> record
    this.order = []; // requestIds in start order
    this.console = [];
    this.exceptions = [];
    this.inflight = new Set();
  }

  async open() {
    const { targetId } = await this.b.send("Target.createTarget", { url: "about:blank", browserContextId: this.id });
    this.targetId = targetId;
    this.off = this.b.on((m) => this.onEvent(m));
    const { sessionId } = await this.b.send("Target.attachToTarget", { targetId, flatten: true });
    this.page = sessionId;
    this.sessions.set(sessionId, { type: "page" });
    await this.setupSession(sessionId, "page");
  }

  async setupSession(sid, type) {
    const s = (m, p) => this.b.send(m, p, sid).catch((e) => ({ error: e.message }));
    await s("Network.enable", {});
    await s("Runtime.enable", {});
    await s("Log.enable", {});
    if (type === "page") await s("Page.enable", {});
    if (this.opts.cacheDisabled) await s("Network.setCacheDisabled", { cacheDisabled: true });
    if (this.opts.network) await s("Network.emulateNetworkConditions", { offline: false, ...this.opts.network });
    if (this.opts.cpu && this.opts.cpu > 1) {
      const r = await s("Emulation.setCPUThrottlingRate", { rate: this.opts.cpu });
      this.sessions.get(sid).cpuThrottle = r && r.error ? `not supported: ${r.error}` : `rate ${this.opts.cpu}`;
    }
    await s("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: true, flatten: true });
    if (type !== "page") await s("Runtime.runIfWaitingForDebugger", {});
  }

  onEvent(m) {
    const sid = m.sessionId;
    if (m.method === "Target.attachedToTarget" && sid && this.sessions.has(sid)) {
      const child = m.params.sessionId;
      const info = m.params.targetInfo;
      this.sessions.set(child, { type: info.type, url: info.url });
      this.setupSession(child, info.type);
      return;
    }
    if (!sid || !this.sessions.has(sid)) return;
    const p = m.params;
    switch (m.method) {
      case "Network.requestWillBeSent": {
        if (!this.requests.has(p.requestId)) {
          this.requests.set(p.requestId, { url: p.request.url, method: p.request.method, type: p.type,
            session: this.sessions.get(sid).type, t0: p.timestamp, status: null, wire: 0, body: null,
            fromCache: false, failed: null, done: false });
          this.order.push(p.requestId);
          // Only same-machine requests count for idle detection: a blocked third-party image (e.g. posters behind
          // a proxy) can hang for a long time and is not part of the page's own data flow.
          // opts.idleOrigin (P2A): also count requests to that origin (a remote site under test, e.g. Pages).
          if (/^http:\/\/(127\.0\.0\.1|localhost)[:/]/.test(p.request.url)
            || (this.opts.idleOrigin && p.request.url.startsWith(this.opts.idleOrigin))) this.inflight.add(p.requestId);
        }
        break;
      }
      case "Network.requestServedFromCache": {
        const r = this.requests.get(p.requestId); if (r) r.fromCache = "memory";
        break;
      }
      case "Network.responseReceived": {
        const r = this.requests.get(p.requestId);
        if (r) {
          r.status = p.response.status;
          const cl = p.response.headers["Content-Length"] ?? p.response.headers["content-length"];
          r.body = cl != null ? Number(cl) : null;
          if (p.response.fromDiskCache) r.fromCache = "disk";
          r.mime = p.response.mimeType;
          // P2A: CDP ResourceTiming (ms offsets from timing.requestTime) and cache headers, for TTFB on remote sites.
          r.timing = p.response.timing || null;
          r.protocol = p.response.protocol;
          const hd = p.response.headers || {};
          r.xcache = hd["x-cache"] ?? hd["X-Cache"] ?? null;
        }
        break;
      }
      case "Network.loadingFinished": {
        const r = this.requests.get(p.requestId);
        if (r) { r.wire = p.encodedDataLength; r.t1 = p.timestamp; r.done = true; }
        this.inflight.delete(p.requestId);
        break;
      }
      case "Network.loadingFailed": {
        const r = this.requests.get(p.requestId);
        if (r) { r.failed = p.errorText + (p.canceled ? " (canceled)" : ""); r.t1 = p.timestamp; r.done = true; }
        this.inflight.delete(p.requestId);
        break;
      }
      case "Runtime.consoleAPICalled":
        this.console.push({ session: this.sessions.get(sid).type, type: p.type,
          text: (p.args || []).map((a) => a.value ?? a.description ?? "").join(" ") });
        break;
      case "Runtime.exceptionThrown":
        this.exceptions.push({ session: this.sessions.get(sid).type,
          text: p.exceptionDetails.exception?.description || p.exceptionDetails.text });
        break;
      case "Log.entryAdded":
        this.console.push({ session: this.sessions.get(sid).type, type: `log:${p.entry.level}`,
          text: p.entry.text, url: p.entry.url, source: p.entry.source });
        break;
    }
  }

  // Evaluate an expression in the page and return its value (promises awaited).
  async eval(expr) {
    const r = await this.b.send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true },
      this.page);
    if (r.exceptionDetails) throw new Error(`eval: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
    return r.result.value;
  }

  // Run `source` in every new document of this page before its own scripts (Page.addScriptToEvaluateOnNewDocument).
  async addInit(source) {
    return this.b.send("Page.addScriptToEvaluateOnNewDocument", { source }, this.page);
  }

  async navigate(url) {
    return this.b.send("Page.navigate", { url }, this.page);
  }

  async waitFor(expr, { timeout = 30000, interval = 15 } = {}) {
    const t0 = Date.now();
    for (;;) {
      const v = await this.eval(expr).catch(() => null);
      if (v) return v;
      if (Date.now() - t0 > timeout) throw new Error(`timeout waiting for ${expr}`);
      await sleep(interval);
    }
  }

  // Wait until no request has been in flight for `quiet` ms.
  async idle({ quiet = 250, timeout = 60000 } = {}) {
    const t0 = Date.now();
    let since = Date.now();
    for (;;) {
      if (this.inflight.size > 0) since = Date.now();
      if (Date.now() - since >= quiet) return;
      if (Date.now() - t0 > timeout) throw new Error(`network not idle: ${[...this.inflight].length} in flight`);
      await sleep(20);
    }
  }

  mark() { return this.order.length; }
  since(markIdx) { return this.order.slice(markIdx).map((id) => this.requests.get(id)); }

  async key(key, { shift = false } = {}) {
    const codes = { Tab: 9, Enter: 13, Escape: 27 };
    const base = { key, code: key, windowsVirtualKeyCode: codes[key], nativeVirtualKeyCode: codes[key],
      modifiers: shift ? 8 : 0 };
    await this.b.send("Input.dispatchKeyEvent", { type: "rawKeyDown", ...base }, this.page);
    if (key === "Enter") await this.b.send("Input.dispatchKeyEvent", { type: "char", text: "\r", ...base }, this.page);
    await this.b.send("Input.dispatchKeyEvent", { type: "keyUp", ...base }, this.page);
  }
  async type(text) { await this.b.send("Input.insertText", { text }, this.page); }

  async heap() {
    const out = {};
    for (const [sid, s] of this.sessions) {
      const r = await this.b.send("Runtime.getHeapUsage", {}, sid).catch(() => null);
      if (r) out[s.type] = (out[s.type] || 0) + r.usedSize;
    }
    return out;
  }

  async close() {
    this.off && this.off();
    try { await this.b.send("Target.closeTarget", { targetId: this.targetId }); } catch { /* ignore */ }
    try { await this.b.send("Target.disposeBrowserContext", { browserContextId: this.id }); } catch { /* ignore */ }
  }
}

export function stats(xs) {
  const v = xs.filter((x) => typeof x === "number" && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return { n: 0 };
  const q = (p) => v[Math.min(v.length - 1, Math.ceil(p * v.length) - 1)];
  const med = v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2;
  const r = (x) => Math.round(x * 10) / 10;
  return { n: v.length, median: r(med), p95: r(q(0.95)), max: r(v[v.length - 1]), min: r(v[0]) };
}
