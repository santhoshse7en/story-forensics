"""Turn an overview into an FTS5 OR-query (lowercase alnum tokens, len >= 3, minus a small stopword list)."""
import re

STOP = set("""the and for with his her their its this that from into who when where what which while are was were
has have had but not they them him she he you your our out all one two can will would about after before over
than then there these those through until upon also just only more most some such very own being been off yet""".split())


def query(text):
    toks = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if len(w) >= 3 and w not in STOP and w not in toks: toks.append(w)
    return " OR ".join(f'"{w}"' for w in toks)


if __name__ == "__main__":  # self-test
    assert query("The man and THE man's dog, 1999!") == '"man" OR "dog" OR "1999"'
    assert query("a an of") == ""
    print("fts_query self-test ok")
