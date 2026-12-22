// Documented relations for the pilot pairs. Sourced from 01's docs/research/cinema/P1_EVAL_PAIRS.md
// (Wikidata P144 "based on", P4969 "derivative work"). Facts about the films, separate from text evidence.

export const CASEBOOK = [
  { a: 11878, b: 391, kind: "Remake (Wikidata)",
    fact: "Wikidata records A Fistful of Dollars as based on Yojimbo (P144, P4969). Both are also recorded as based on Dashiell Hammett's novel Red Harvest.",
    refs: ["Q20475", "Q76479"] },
  { a: 10775, b: 1422, kind: "Remake (Wikidata)",
    fact: "Wikidata records The Departed as based on Infernal Affairs (P144, P4969).",
    refs: ["Q714057", "Q172975"] },
  { a: 69636, b: 14070, kind: "Remake (Wikidata)",
    fact: "Wikidata records the 2008 Hindi Ghajini as based on the 2005 Tamil Ghajini (P144).",
    refs: ["Q2737320", "Q531340"] },
  { a: 244049, b: 330421, kind: "Remake (Wikidata)",
    fact: "Wikidata records Papanasam as a derivative work of Drishyam (P4969).",
    refs: ["Q15401703", "Q18129183"] },
  { a: 84368, b: 19025, kind: "Remake (Wikidata)",
    fact: "Wikidata records Bhool Bhulaiyaa as based on Manichitrathazhu (P144).",
    refs: ["Q3530081", "Q3764588"] },
];

export function relationFor(a, b) {
  return CASEBOOK.find((c) => (c.a === a && c.b === b) || (c.a === b && c.b === a)) || null;
}

export const wikidataUrl = (q) => `https://www.wikidata.org/wiki/${q}`;
