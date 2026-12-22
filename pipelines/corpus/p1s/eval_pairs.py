"""Evaluation pairs for the P1 proof slice, transcribed by 02 from 01's docs/research/cinema/P1_EVAL_PAIRS.md
(2026-12-22) and 03's experiments/retrieval/p0/pilot_pairs.py. 01 owns the relations; this file only copies them.

Row: (a, b, relation, source_ref, tags). Direction a -> b = source -> derivative for remakes/influence.
Relations: remake (validated, §2 / §4 known positives / pilot kept in §5), same_source (§5 fix, §6d),
influence (§3), influence_contested (§3 I3 note, transitive only), negative (§4 and pilot negatives),
remake_candidate (§6b/§6c, WD-linked, NOT validated by 01).
"""
from itertools import combinations

# 01 §2: validated remake pairs (P1-P21, P5b) and the P15 correction (346 -> 333484, 2016 film).
VALIDATED = [
    (244049, 328370, "remake", "EVAL §2 P1", ""),
    (244049, 279450, "remake", "EVAL §2 P2", ""),
    (244049, 330421, "remake", "EVAL §2 P3", ""),
    (244049, 352173, "remake", "EVAL §2 P4", "title_shared"),
    (244049, 652783, "remake", "EVAL §2 P5", ""),
    (244049, 506576, "remake", "EVAL §2 P5b", ""),
    (84368, 19025, "remake", "EVAL §2 P6", ""),
    (150768, 21614, "remake", "EVAL §2 P7", "short_overview_side"),
    (473234, 577328, "remake", "EVAL §2 P8", "same_director"),
    (23381, 22717, "remake", "EVAL §2 P9", ""),
    (40909, 102632, "remake", "EVAL §2 P10", ""),
    (94965, 63647, "remake", "EVAL §2 P11", ""),
    (69636, 14070, "remake", "EVAL §2 P12", "title_shared;same_director"),
    (432139, 851783, "remake", "EVAL §2 P13", "easy_shared_names"),
    (10775, 1422, "remake", "EVAL §2 P14", ""),
    (346, 966, "remake", "EVAL §2 P15", "short_overview_side"),
    (346, 333484, "remake", "EVAL §2 P15 correction (2016 film)", ""),
    (11878, 391, "remake", "EVAL §2 P16", "also_same_source;unlicensed"),
    (2671, 565, "remake", "EVAL §2 P17", "also_same_source"),
    (1902, 1903, "remake", "EVAL §2 P18", ""),
    (304410, 776503, "remake", "EVAL §2 P19", ""),
    (13310, 41402, "remake", "EVAL §2 P20", "also_same_source"),
    (62756, 70590, "remake", "EVAL §2 P21", ""),
    # 01 §3 influence
    (238, 29971, "influence", "EVAL §3 I1", "short_overview_side"),
    (238, 20968, "influence", "EVAL §3 I2", ""),
    (77, 69636, "influence", "EVAL §3 I3", "contested"),
    (77, 14070, "influence_contested", "EVAL §3 I3 note (transitive only)", "contested"),
    # 01 §4 hard negatives
    (13939, 98, "negative", "EVAL §4 N1", ""),
    (2501, 861, "negative", "EVAL §4 N2", ""),
    (278, 10734, "negative", "EVAL §4 N3", ""),
    (9772, 225574, "negative", "EVAL §4 N4", ""),
    (597, 551, "negative", "EVAL §4 N5", "short_overview_side"),
    (1366, 14163, "negative", "EVAL §4 N6", "cross_language"),
    (984, 70590, "negative", "EVAL §4 N7", "cross_language"),
    (578, 9360, "negative", "EVAL §4 N8", ""),
    (10330, 372058, "negative", "EVAL §4 N9", "cross_language"),
    (138843, 107937, "negative", "EVAL §4 N10", "cross_language"),
    # 01 §4 "known positives to exclude" (WD P4969): remakes of one negative side
    (13939, 395990, "remake", "EVAL §4 N1 known positive (WD P4969)", ""),
    (861, 64635, "remake", "EVAL §4 N2 known positive (WD P4969)", ""),
    (9360, 1234731, "remake", "EVAL §4 N8 known positive (WD P4969)", ""),
]

# 03's pilot list as corrected by 01 §5. Pairs already in VALIDATED are merged by (a, b) later.
PILOT = [
    (244049, 330421, "remake", "PILOT; EVAL §5", ""),
    (244049, 352173, "remake", "PILOT; EVAL §5", ""),
    (10775, 1422, "remake", "PILOT; EVAL §5", ""),
    (2671, 565, "remake", "PILOT; EVAL §5", ""),
    (13310, 41402, "remake", "PILOT; EVAL §5", ""),
    (11878, 391, "remake", "PILOT; EVAL §5", ""),
    (432139, 851783, "remake", "PILOT; EVAL §5", ""),
    (346, 966, "remake", "PILOT; EVAL §5", ""),
    (8740, 1644, "remake", "PILOT; EVAL §5 (WP remake, same novel)", "also_same_source"),
    (1902, 1903, "remake", "PILOT; EVAL §5", ""),
    (11838, 1970, "remake", "PILOT; EVAL §5", ""),
    (8329, 13812, "remake", "PILOT; EVAL §5", ""),
    (26610, 320, "remake", "PILOT; EVAL §5", ""),
    (15472, 65754, "same_source", "PILOT; EVAL §5 fix: same-novel adaptation, not a remake", ""),
    (670, 87516, "remake", "PILOT; EVAL §5", ""),
    (69636, 14070, "remake", "PILOT; EVAL §5", ""),
    (473234, 577328, "remake", "PILOT; EVAL §5", ""),
    (23381, 22717, "remake", "PILOT; EVAL §5", ""),
    (158773, 73582, "remake", "PILOT; EVAL §5", ""),
    (84368, 19025, "remake", "PILOT; EVAL §5", ""),
    (84368, 53122, "remake", "PILOT; EVAL §5", ""),
    (77338, 440472, "remake", "PILOT; EVAL §5", ""),
    (4484, 11000, "remake", "PILOT; EVAL §5", ""),
    (11239, 4380, "remake", "PILOT; EVAL §5 (WP only)", ""),
    (18079, 14198, "remake", "PILOT; EVAL §5", ""),
    (47848, 9475, "remake", "PILOT; EVAL §5", ""),
    (587030, 965606, "remake", "PILOT; EVAL §5 (WP only)", ""),
    (278, 10734, "negative", "PILOT NEGATIVES; EVAL §5 (no WD link)", ""),
    (8681, 10999, "negative", "PILOT NEGATIVES; EVAL §5 (no WD link)", ""),
    (562, 9772, "negative", "PILOT NEGATIVES; EVAL §5 (no WD link)", ""),
    (98, 197, "negative", "PILOT NEGATIVES; EVAL §5 (no WD link)", ""),
    (11036, 597, "negative", "PILOT NEGATIVES; EVAL §5 (no WD link)", ""),
]

# 01 §6b (X), §6c (Y): WD-linked candidates, not validated. Includes the "also ->" chain members named in the notes.
CANDIDATES = [
    (595165, 21459, "X1"), (407984, 306370, "X2"), (262331, 308230, "X3"), (262331, 319782, "X4"),
    (304281, 463321, "X5"), (304281, 891095, "X5 note"), (37941, 91310, "X6"), (146671, 404579, "X7"),
    (242911, 244237, "X8"), (73583, 65946, "X9"), (73583, 423343, "X9 note"), (73583, 69511, "X9 note"),
    (485789, 702550, "X10"), (277953, 537571, "X11"), (676792, 915867, "X12"), (706872, 1029827, "X13"),
    (20453, 69537, "X14"), (44425, 78847, "X15"), (38022, 66325, "X16"), (38022, 331543, "X16 note"),
    (158773, 58723, "X17"), (158773, 1512165, "X17 note"), (158773, 86719, "X17 note"),
    (135212, 270781, "X18"), (372297, 751858, "X19"), (31626, 63813, "X20"), (31626, 787261, "X20 note"),
    (82322, 63822, "X21"), (69504, 204395, "X22"), (240214, 66520, "X23"), (84368, 282554, "X24"),
    (84368, 609956, "X24 note; §2b P6 note"), (49029, 1499044, "X25"), (297125, 512866, "X26"),
    (31629, 407675, "X27"), (80880, 912021, "X28"), (80880, 69512, "X28 note"), (80880, 1095950, "X28 note"),
    (40909, 961133, "X29"), (378227, 699966, "X30"), (369865, 496635, "X31"),
    (411088, 581361, "Y1"), (411088, 607310, "Y2"), (79070, 363178, "Y3"), (79070, 1014390, "Y3 note"),
    (77338, 369925, "Y4"), (13, 601635, "Y5"), (313108, 569594, "Y6"), (12102, 16894, "Y7"),
    (1824, 308279, "Y8"), (244049, 1699756, "Y9"), (79660, 375784, "Y10"), (3782, 760099, "Y11"),
    (348678, 937278, "Y12"), (25376, 290751, "Y13"), (4552, 14254, "Y14"), (144, 795, "Y15"),
    (204, 38985, "Y16"), (252822, 438650, "Y17"), (8265, 48415, "Y18"),
]

# 01 §6d: groups sharing a non-film source. Every pair inside a group is "same_source".
SHARED_SOURCE_GROUPS = {
    "Devdas novel Q11169650": [848451, 320262, 306373, 136627, 1230713, 685057, 1115734, 15917, 15977],
    "Macbeth Q130283": [21265, 413637, 3777, 96171],
    "Othello Q26833": [14705, 285259, 11065],
    "Hamlet Q41567": [280795, 401948, 10549],
    "Twelve Angry Men Q13709586": [55658, 272676, 389, 20714],
    "Count of Monte Cristo Q191838": [277952, 262408, 279299, 11362],
    "Cyrano de Bergerac Q1048916": [49031, 11584],
}


def all_pairs():
    """Return (pairs, reason_by_id). Pairs merged on the unordered id pair; first relation wins, refs joined.
    reason_by_id: 'pilot' for any member of PILOT, 'eval_pair' for §2-§4, 'indian_pair' for §6b/§6c/§6d."""
    rows = []
    for a, b, rel, ref, tags in PILOT:
        rows.append((a, b, rel, ref, tags, "pilot"))
    for a, b, rel, ref, tags in VALIDATED:
        rows.append((a, b, rel, ref, tags, "eval_pair"))
    for a, b, ref in CANDIDATES:
        sec = "§6b" if ref.startswith("X") else "§6c"
        rows.append((a, b, "remake_candidate", f"EVAL {sec} {ref}", "unvalidated", "indian_pair"))
    for name, ids in SHARED_SOURCE_GROUPS.items():
        for a, b in combinations(ids, 2):
            rows.append((a, b, "same_source", f"EVAL §6d {name}", "unvalidated", "indian_pair"))
    merged = {}
    for a, b, rel, ref, tags, origin in rows:
        k = (min(a, b), max(a, b))
        if k in merged:
            m = merged[k]
            if rel != m["relation"]:
                raise ValueError(f"relation conflict for {k}: {m['relation']} vs {rel}")
            m["source_ref"] += " | " + ref
            m["tags"] = ";".join(sorted(set(filter(None, (m["tags"] + ";" + tags).split(";")))))
            m["origins"].add(origin)
        else:
            merged[k] = {"a": a, "b": b, "relation": rel, "source_ref": ref, "tags": tags, "origins": {origin}}
    rank = {"pilot": 0, "eval_pair": 1, "indian_pair": 2}
    reason = {}
    for m in merged.values():
        for i in (m["a"], m["b"]):
            best = min(m["origins"], key=rank.get)
            if i not in reason or rank[best] < rank[reason[i]]:
                reason[i] = best
    return list(merged.values()), reason
