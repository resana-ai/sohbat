"""The few delivery metrics shown to a person about their own practice (spec §7: pace and filler
words are for practice and for the practising person only).

This module is never imported by the employer-facing report code; a test enforces that. Nothing
here goes to a recruiter, a report or an event.
"""

import re

from sohbat_common.heuristics import word_count
from sohbat_common.persian import search_key

_FILLERS_FA = re.compile(r"\b(?:ام+|اِ+|اوم+|یعنی|خب|خوب|مثلاً|مثلا|در واقع|اصطلاحاً|بالاخره)\b")
_FILLERS_EN = re.compile(
    r"\b(?:u+m+|u+h+|er|erm|like|you know|basically|actually|sort of|kind of|i mean)\b"
)


def metrics(text: str, duration_ms: int | None) -> dict[str, float | int | None]:
    key = search_key(text)
    fillers = len(_FILLERS_FA.findall(key)) + len(_FILLERS_EN.findall(key))
    words = word_count(text)
    wpm = round(words / (duration_ms / 60000), 1) if duration_ms and duration_ms >= 5000 else None
    return {"words": words, "filler_words": fillers, "words_per_minute": wpm}
