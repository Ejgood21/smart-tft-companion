"""Common normalization and conservative OCR glyph comparisons."""

import re
import unicodedata

GLYPH_FOLD = str.maketrans({"0": "o", "1": "i", "l": "i", "5": "s", "8": "b"})


def normalize_name(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    # Plus signs and numbers distinguish named variants.
    return "".join(ch for ch in text if ch.isascii() and (ch.isalnum() or ch == "+"))


def variant_base(text: str) -> str:
    return normalize_name(re.sub(r"(?:\+{1,3}|\s+(?:I{1,3}|IV|[0-9]+))$", "", text, flags=re.I))


def glyph_key(value: str) -> str:
    tail = re.search(r"(?:\+{1,2}|iii|ii|iv|[0-9]+)$", value)
    end = tail.start() if tail else len(value)
    return value[:end].translate(GLYPH_FOLD).replace("rn", "m").replace("vv", "w") + value[end:]


def single_glyph_change(name: str, key: str) -> bool:
    if glyph_key(name) != glyph_key(key):
        return False
    # A single glyph may occupy two characters when OCR reads rn/m or vv/w.
    start = 0
    while start < min(len(name), len(key)) and name[start] == key[start]:
        start += 1
    end = 0
    while end < min(len(name), len(key)) - start and name[-end - 1] == key[-end - 1]:
        end += 1
    left = name[start:len(name) - end]
    right = key[start:len(key) - end]
    return len(left) == len(right) == 1 or {left, right} in ({"rn", "m"}, {"vv", "w"})


def one_edit(left: str, right: str) -> bool:
    if len(left) > len(right):
        left, right = right, left
    if len(right) - len(left) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right)) <= 1
    first = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), len(left))
    return left[first:] == right[first + 1:]
