"""Keyword matching for English and Chinese, plus a check for obvious secrets.

A personal store holds hundreds of memories, not millions, so ranking happens
in Python over all of them. Postgres full-text search does not split Chinese
into words out of the box, which would make Chinese queries miss.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Sequence

_CJK = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_TOKEN = re.compile(rf"[{_CJK}]+|[^\W_{_CJK}]+")
_IS_CJK = re.compile(rf"[{_CJK}]")
_STOP = frozenset(
    "a an and are as at be by do does for from has have how i in is it my of on "
    "or that the their they this to user users was what when where which who with "
    "的 了 是 我 在 和 用户".split()
)


def tokens(text: str) -> set[str]:
    """Words for alphabetic text, overlapping two-character pieces for Chinese."""
    found: set[str] = set()
    for run in _TOKEN.findall(unicodedata.normalize("NFKC", text).lower()):
        if _IS_CJK.match(run):
            pieces = [run] if len(run) == 1 else [run[i : i + 2] for i in range(len(run) - 1)]
            found.update(pieces)
        else:
            if len(run) > 3 and run.endswith("s") and not run.endswith("ss"):
                run = run[:-1]
            found.add(run)
    return found - _STOP


def rank(query: str, documents: Sequence[str]) -> list[tuple[int, float]]:
    """Return (index, score) for matching documents, best first. Scores are 0 to 1."""
    wanted = tokens(query)
    if not wanted:
        return []
    docs = [tokens(d) for d in documents]
    weight = {
        t: math.log(1 + (len(docs) + 1) / (1 + sum(t in d for d in docs))) for t in wanted
    }
    total = sum(weight.values())
    scored = [(i, sum(weight[t] for t in wanted & d) / total) for i, d in enumerate(docs)]
    return sorted((s for s in scored if s[1] > 0), key=lambda s: -s[1])


def similarity(a: str, b: str) -> float:
    """Share of tokens two texts have in common, 0 to 1."""
    x, y = tokens(a), tokens(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


_SECRET_PATTERNS = {
    "a Social Security number": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "an API key or token": re.compile(
        r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|xai-\w{20,}|"
        r"AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,})"
    ),
}
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def find_secret(text: str) -> str | None:
    """Name the kind of secret in the text, if there is an obvious one."""
    for name, pattern in _SECRET_PATTERNS.items():
        if pattern.search(text):
            return name
    for match in _CARD.finditer(text):
        if _luhn(re.sub(r"\D", "", match.group())):
            return "a payment card number"
    return None
