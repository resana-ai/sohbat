"""Mask personal data before a transcript or an ad leaves for a model (spec §7 "evaluator input").

Core's ``ai`` masks again for external routes; this is the product's own first line: names, phone
numbers, e-mail addresses, national ids, cards, IBANs and links are replaced by stable placeholders
so the same person stays the same placeholder inside one transcript.
"""

import re
from collections.abc import Iterable

from sohbat_common.persian import to_latin_digits

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("URL", re.compile(r"(?:https?://|www\.)\S+")),
    ("IBAN", re.compile(r"\bIR\d{2}(?:\s?\d{4}){5}\s?\d{0,2}\b", re.IGNORECASE)),
    ("CARD", re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b")),
    (
        "PHONE",
        re.compile(
            r"(?<!\d)(?:\+|00)?(?:98|0)?9\d{9}(?!\d)|(?<!\d)\+?\d{1,3}[\s-]?\d{2,4}[\s-]?\d{3,4}[\s-]?\d{3,4}(?!\d)"
        ),
    ),
    ("ID", re.compile(r"(?<!\d)\d{10}(?!\d)")),
)


def mask_pii(text: str, names: Iterable[str] = ()) -> str:
    """Replace personal data with ``[PHONE]``, ``[EMAIL]``, ``[NAME]`` … (digits are folded to
    Latin first so Persian-digit numbers are caught)."""
    out = to_latin_digits(text)
    for label, pattern in _PATTERNS:
        out = pattern.sub(f"[{label}]", out)
    for name in sorted(
        {n.strip() for n in names if n and len(n.strip()) >= 2}, key=len, reverse=True
    ):
        out = re.sub(re.escape(name), "[NAME]", out, flags=re.IGNORECASE)
    return out
