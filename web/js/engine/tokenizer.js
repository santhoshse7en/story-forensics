// Tokenizer v1 (03, experiments/retrieval/p1s/p1s_lib.py tokenize; golden/tokenizer_v1.json).
// 1. NFC. 2. Lowercase ASCII A-Z only. 3. Tokens = maximal runs of [a-z0-9]. 4. Drop length < 3 and stopwords.
// No stemming. Duplicates kept, in order. Runs in the browser and in Node.

export const TOKENIZER_VERSION = "v1";

export const STOPWORDS = new Set([
  "about", "after", "all", "also", "and", "are", "been", "before", "being", "but", "can", "for", "from", "had",
  "has", "have", "he", "her", "him", "his", "into", "its", "just", "more", "most", "not", "off", "one", "only",
  "our", "out", "over", "own", "she", "some", "such", "than", "that", "the", "their", "them", "then", "there",
  "these", "they", "this", "those", "through", "two", "until", "upon", "very", "was", "were", "what", "when",
  "where", "which", "while", "who", "will", "with", "would", "yet", "you", "your",
]);

export function tokenize(text) {
  const t = String(text ?? "").normalize("NFC");
  const out = [];
  let cur = "";
  const flush = () => {
    if (cur.length >= 3 && !STOPWORDS.has(cur)) out.push(cur);
    cur = "";
  };
  for (let i = 0; i < t.length; i++) {
    let c = t.charCodeAt(i);
    if (c >= 65 && c <= 90) c += 32; // A-Z only
    if ((c >= 97 && c <= 122) || (c >= 48 && c <= 57)) cur += String.fromCharCode(c);
    else if (cur) flush();
  }
  if (cur) flush();
  return out;
}

// Share of letters that are ASCII (frontend.md 1.2 item 5). Letters = Unicode \p{L}.
export function asciiLetterShare(text) {
  let all = 0, ascii = 0;
  for (const ch of String(text ?? "")) {
    if (/\p{L}/u.test(ch)) {
      all++;
      if (ch.charCodeAt(0) < 128) ascii++;
    }
  }
  return all === 0 ? 1 : ascii / all;
}
