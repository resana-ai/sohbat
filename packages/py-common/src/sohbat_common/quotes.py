"""Quote verification: every quote of a report must be found verbatim in the transcript of the
time range it claims (spec §7 "evaluator rules"). Matching is done after normalising Persian
letter forms, digits, half-spaces and punctuation, so «علی رو» and «علي رو» are the same text.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from sohbat_common.persian import normalize_text

_PUNCT = re.compile(r"[\s.,;:!?؟،؛…\"'«»()\[\]{}<>\-–—_/\\|*]+")


def canonical(text: str) -> str:
    """The form quotes and transcripts are compared in."""
    return _PUNCT.sub(" ", normalize_text(text).replace("‌", " ")).casefold().strip()


class Timed(Protocol):
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True, slots=True)
class QuoteMatch:
    verified: bool
    start_ms: int
    end_ms: int
    segment_index: int | None = None


def verify_quote(
    quote: str, segments: Sequence[Timed], *, window: tuple[int, int] | None = None
) -> QuoteMatch:
    """Find ``quote`` inside the candidate's segments (optionally only those overlapping
    ``window``). The returned time range is interpolated inside the segment by character offset,
    so playback can start at the quoted words, not at the start of the whole answer."""
    wanted = canonical(quote)
    if len(wanted) < 3:
        return QuoteMatch(False, 0, 0)
    for index, segment in enumerate(segments):
        if window and (segment.end_ms < window[0] or segment.start_ms > window[1]):
            continue
        haystack = canonical(segment.text)
        position = haystack.find(wanted)
        if position < 0:
            continue
        span = max(segment.end_ms - segment.start_ms, 0)
        total = max(len(haystack), 1)
        start = segment.start_ms + round(span * position / total)
        end = segment.start_ms + round(span * (position + len(wanted)) / total)
        return QuoteMatch(True, start, max(end, start + 1), index)
    # a quote may continue across two neighbouring segments of one answer
    joined = " ".join(canonical(s.text) for s in segments)
    if wanted in joined and not window:
        first = segments[0] if segments else None
        last = segments[-1] if segments else None
        if first and last:
            return QuoteMatch(True, first.start_ms, last.end_ms, 0)
    return QuoteMatch(False, 0, 0)


def snippet(text: str, limit: int = 220) -> str:
    """A readable excerpt for evidence: whole sentences up to ``limit`` characters."""
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind("."), cut.rfind("؟"), cut.rfind("?"), cut.rfind("،"), cut.rfind(" "))
    return (cut[: stop if stop > limit // 2 else limit]).strip()


def distinct(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = canonical(item)
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out
