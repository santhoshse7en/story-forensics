// Story DNA: flatten the stored schema (docs/architecture/narrative.md 1.1) into numbered, located elements,
// and draw the "strand": one track per slot, each element placed where its quote sits in the synopsis.

import { h } from "./dom.js";
import { C } from "./copy.js";
import { locateQuote } from "./lining.js";

export const SLOTS = [
  ["premise", "Premise"],
  ["characters", "Characters"],
  ["relationships", "Relationships"],
  ["motivations", "Motivations"],
  ["central_conflict", "Central conflict"],
  ["inciting_incident", "Inciting incident"],
  ["key_events", "Key events"],
  ["turning_points", "Turning points"],
  ["setting", "Setting"],
  ["distinctive_devices", "Distinctive devices"],
  ["resolution", "Resolution"],
];

const ROLE = { protagonist: "protagonist", antagonist: "antagonist", ally: "ally", love_interest: "love interest",
  family: "family", victim: "victim", authority: "authority", other: "other" };

// Returns {slots: [{key, label, status, items: [{n, key, text, quote, at, verdict}]}], elements: [...]} for one film.
export function flattenDna(rec, excerpt, startN = 1) {
  const d = rec.dna;
  const verdicts = new Map((rec.review || []).map(([k, v, note]) => [k, { v, note }]));
  const chars = new Map(((d.characters && d.characters.items) || []).map((c) => [c.id, c]));
  const who = (id) => { const c = chars.get(id); return c ? (c.name || c.descriptor || id) : id; };
  // A short reference to a character: the name, else the first four words of the descriptor. Never a span quote.
  const short = (id) => {
    const c = chars.get(id);
    if (!c) return null;
    if (c.name) return c.name;
    const w = String(c.descriptor || "").split(/\s+/).filter(Boolean);
    return w.length ? w.slice(0, 4).join(" ") + (w.length > 4 ? "…" : "") : null;
  };
  // Model text may refer to characters by internal id ("lover of c1") or use snake_case types; show words instead.
  const tidy = (t) => String(t).replace(/\bc(\d+)\b/g, (m) => short(m) || "a character").replace(/_/g, " ");
  let n = startN;
  const elements = [];
  const slots = SLOTS.map(([key, label]) => {
    const s = d[key];
    const out = { key, label, status: "not_in_source", items: [] };
    if (!s) return out;
    const push = (item, idx, text) => {
      const vk = idx == null ? key : `${key}.${idx}`;
      const el = { n: n++, key, label, text, quote: item.span ? item.span.quote : null, span: item.span || null,
        at: locateQuote(excerpt, item.span), verdict: verdicts.get(vk) || null };
      out.items.push(el);
      elements.push(el);
    };
    if (key === "setting") {
      for (const part of ["time", "place", "milieu"]) {
        const p = s[part];
        if (p && p.status === "stated") push(p, part, `${part}: ${p.text}`);
      }
    } else if (Array.isArray(s.items)) {
      s.items.forEach((it, i) => {
        let text = it.text || it.descriptor || "";
        if (key === "characters") text = `${it.name ? `${it.name}, ` : ""}${it.descriptor || ""} (${ROLE[it.role] || it.role})`;
        if (key === "relationships") {
          const a = short(it.a), b = short(it.b), t = `“${String(it.type).replace(/_/g, " ")}” (model's label)`;
          text = a && b ? `${a} and ${b}: ${t}` : t;
        }
        if (key === "motivations") text = `${who(it.character)}: ${it.text}`;
        push(it, i, tidy(text));
      });
    } else if (s.status === "stated") {
      push(s, null, tidy(s.text || ""));
    }
    out.status = out.items.length ? "stated" : "not_in_source";
    return out;
  });
  return { slots, elements };
}

// The strand: tracks scaled to the full synopsis length; the published excerpt cut is marked.
export function strand(flat, fullChars, excerptChars) {
  const total = Math.max(fullChars || 0, excerptChars || 0, 1);
  const cutPct = excerptChars && fullChars > excerptChars ? (excerptChars / total) * 100 : null;
  const rows = flat.slots.map((s) => {
    const track = h("div", { class: "strand-track" });
    if (cutPct != null) track.append(h("span", { class: "strand-cut", style: { left: `${cutPct}%` }, title: "End of the published excerpt" }));
    if (s.status === "stated") {
      for (const el of s.items) {
        const sp = el.span;
        if (!sp) continue;
        const left = (sp.start / total) * 100;
        const width = Math.max(1.2, ((sp.end - sp.start) / total) * 100);
        track.append(h("button", { type: "button", class: `strand-seg${el.at ? "" : " out"}`, "data-ev": el.n,
          style: { left: `min(${left}%, calc(100% - max(${width}%, 1.4rem)))`, width: `${width}%` },
          "aria-label": `Element ${el.n}, ${s.label}: ${el.text}. Characters ${sp.start} to ${sp.end}.` },
          h("span", { class: "strand-n" }, String(el.n))));
      }
    } else {
      track.append(h("span", { class: "strand-none" }, C.notInSource));
    }
    return h("div", { class: `strand-row${s.status === "stated" ? "" : " empty"}` },
      h("span", { class: "strand-label" }, s.label), track);
  });
  return h("div", { class: "strand", role: "group", "aria-label": "Story DNA strand" },
    rows,
    h("div", { class: "strand-axis", "aria-hidden": "true" },
      h("span", { class: "strand-label" }), h("div", { class: "strand-ticks" },
        h("span", {}, "Start of synopsis"), cutPct != null ? h("span", { style: { left: `${cutPct}%` } }, "Excerpt ends") : null,
        h("span", {}, `${total} characters`))));
}

export function verdictChip(v) {
  if (!v) return h("span", { class: "chip" }, "Not reviewed");
  return h("span", { class: "chip verdict", title: C.verdicts[v.v] || v.v }, `${v.v} · ${C.verdicts[v.v] ? C.verdicts[v.v].split(":")[0] : v.v}`);
}

export function elementIndex(flat) {
  return h("ol", { class: "dna-index" }, flat.elements.map((el) => h("li", { class: "dna-el", "data-ev": el.n },
    h("button", { type: "button", class: "ev-key", "data-ev": el.n, "aria-label": `Element ${el.n}` }, String(el.n)),
    h("div", { class: "dna-el-body" },
      h("p", { class: "dna-el-slot slug" }, el.label),
      h("p", { class: "dna-el-text" }, el.text, h("span", { class: "reading-tag" }, C.readingNote)),
      el.quote ? h("blockquote", { class: "dna-quote" }, `“${el.quote}”`) : null,
      !el.at && el.quote ? h("p", { class: "tiny faint" }, C.outsideExcerpt) : null,
      h("div", { class: "dna-el-meta" }, verdictChip(el.verdict)),
      el.verdict && el.verdict.note ? h("details", { class: "note-disclose" }, h("summary", {}, "Reviewer's note"), h("p", { class: "tiny faint" }, el.verdict.note)) : null))));
}
