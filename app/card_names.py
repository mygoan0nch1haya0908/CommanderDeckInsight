"""卡名排版归一化。只去除已知导出标记，保留卡名内部标点。"""

import re
import unicodedata

PUNCTUATION = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "“": '"', "”": '"',
                             "‐": "-", "‑": "-", "–": "-", "\u200b": None,
                             "\u200c": None, "\u200d": None, "\ufeff": None, "\u2060": None})
PRINT_SUFFIX = re.compile(
    r"(?:^|\s)(?:\[[^\[\]]+\]|\([A-Z0-9]{2,7}\)|\((?:foil|etched foil)\))"
    r"(?:\s+#?[A-Z]*\d+[a-z★†-]*)?$|(?:^|\s)(?:\*(?:f|e|foil|cmdr|commander)\*|★)$", re.I
)


def clean_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).translate(PUNCTUATION).split())


def normalize_name(text: str) -> str:
    name = re.sub(r"\s*//\s*|\s+/\s+|(?<=[^\W\d_])\s*/\s*(?=[^\W\d_])", " // ", clean_text(text))
    return re.sub(r"\s*,\s*(?=[^\d\s])", ", ", name).strip()


def exported_name(text: str) -> str:
    name = re.sub(r"^\[[^\]]+\]\s*", "", clean_text(text))
    name = re.split(r"\s+#(?!\d+\b)", name, maxsplit=1)[0].strip()
    while match := PRINT_SUFFIX.search(name):
        name = name[:match.start()].strip()
    return normalize_name(name)
