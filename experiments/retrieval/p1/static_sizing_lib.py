"""Tokenizer and varint shared by the browser-index sizing scripts (must match what the browser would do)."""
import re

import common  # noqa: F401  (puts ../p0 on sys.path)
from fts_query import STOP

TOK = re.compile(r"[a-z0-9]+")


def toks(t):
    """Lowercase ASCII alnum tokens, len >= 3, minus the P0 stopword list. No stemming."""
    return [w for w in TOK.findall(t.lower()) if len(w) >= 3 and w not in STOP]


def varint(n):
    """LEB128 unsigned varint."""
    b = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        if n: b.append(x | 0x80)
        else:
            b.append(x); return bytes(b)


if __name__ == "__main__":  # self-test
    assert varint(0) == b"\x00" and varint(127) == b"\x7f" and varint(128) == b"\x80\x01" and varint(300) == b"\xac\x02"
    assert toks("The man's DOG ran to 1999 Paris!") == ["man", "dog", "ran", "1999", "paris"]
    print("static_sizing_lib self-test ok")
