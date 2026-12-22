"""P0 pilot pairs (author-chosen, n=27 positive pairs, 5 same-trope negatives). NOT a benchmark.

Each positive is (source_tmdb_id, remake_tmdb_id, label). tmdb_ids were resolved by read-only SQL on
cinematic-universe/data/tmdb/cinematic.sqlite (title + original_language + year); see P0_RETRIEVAL_BASELINE.md.
All are movies (catalog kind == 'film').
"""

POSITIVES = [
    (244049, 330421, "Drishyam (ml 2013) -> Papanasam (ta 2015)"),
    (244049, 352173, "Drishyam (ml 2013) -> Drishyam (hi 2015)"),
    (10775, 1422, "Infernal Affairs (cn 2002) -> The Departed (en 2006)"),
    (2671, 565, "Ring (ja 1998) -> The Ring (en 2002)"),
    (13310, 41402, "Let the Right One In (sv 2008) -> Let Me In (en 2010)"),
    (11878, 391, "Yojimbo (ja 1961) -> A Fistful of Dollars (it 1964)"),
    (432139, 851783, "Vikram Vedha (ta 2017) -> Vikram Vedha (hi 2022)"),
    (346, 966, "Seven Samurai (ja 1954) -> The Magnificent Seven (en 1960)"),
    (8740, 1644, "Spoorloos (nl 1988) -> The Vanishing (en 1993)"),
    (1902, 1903, "Abre los ojos (es 1997) -> Vanilla Sky (en 2001)"),
    (11838, 1970, "Ju-on: The Grudge (ja 2002) -> The Grudge (en 2004)"),
    (8329, 13812, "[REC] (es 2007) -> Quarantine (en 2008)"),
    (26610, 320, "Insomnia (no 1997) -> Insomnia (en 2002)"),
    (15472, 65754, "Man som hatar kvinnor (sv 2009) -> The Girl with the Dragon Tattoo (en 2011)"),
    (670, 87516, "Oldboy (ko 2003) -> Oldboy (en 2013)"),
    (69636, 14070, "Ghajini (ta 2005) -> Ghajini (hi 2008)"),
    (473234, 577328, "Arjun Reddy (te 2017) -> Kabir Singh (hi 2019)"),
    (23381, 22717, "Pokiri (te 2006) -> Wanted (hi 2009)"),
    (158773, 73582, "Bodyguard (ml 2010) -> Bodyguard (hi 2011)"),
    (84368, 19025, "Manichitrathazhu (ml 1993) -> Bhool Bhulaiyaa (hi 2007)"),
    (84368, 53122, "Manichitrathazhu (ml 1993) -> Chandramukhi (ta 2005)"),
    (77338, 440472, "Intouchables (fr 2011) -> The Upside (en 2019)"),
    (4484, 11000, "La Cage aux Folles (fr 1978) -> The Birdcage (en 1996)"),
    (11239, 4380, "Shall we Dance? (ja 1996) -> Shall We Dance? (en 2004)"),
    (18079, 14198, "Nueve reinas (es 2000) -> Criminal (en 2004)"),
    (47848, 9475, "Profumo di donna (it 1974) -> Scent of a Woman (en 1992)"),
    (587030, 965606, "Kaithi (ta 2019) -> Bholaa (hi 2023)"),
]

# Same-trope pairs believed to be unrelated works (author judgement, not verified against a source).
NEGATIVES = [
    (278, 10734, "Shawshank Redemption vs Escape from Alcatraz (prison escape)"),
    (8681, 10999, "Taken vs Commando (kidnapped daughter rescue)"),
    (562, 9772, "Die Hard vs Air Force One (lone hero vs hostage-takers)"),
    (98, 197, "Gladiator vs Braveheart (historical warrior revenge)"),
    (11036, 597, "The Notebook vs Titanic (class-crossed romance)"),
]
