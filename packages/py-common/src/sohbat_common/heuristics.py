"""Plain-language heuristics shared by the conductor's rule-based follow-up selection and the
evaluator's no-model fallback: sentences, answer length, STAR cues and numeric results.

They look at the *content* of the words only. Nothing here reads delivery (speed, accent, fillers,
tone); see ``sohbat_evaluator.practice_metrics`` for the few self-only practice metrics.
"""

import re
from dataclasses import dataclass

from sohbat_common.persian import normalize_text, to_latin_digits

_SENTENCE = re.compile(r"(?<=[.!?؟۔…])\s+|\n+")
_WORD = re.compile(r"[\w؀-ۿ]+", re.UNICODE)
_NUMBER = re.compile(
    r"\d+(?:[.,٫]\d+)?\s*(?:%|٪|درصد|percent|x|برابر|ساعت|روز|هفته|ماه|سال|نفر|مشتری|تومان|ریال|ms|s|hours?|days?|weeks?|months?|users?|customers?)?"
)

STAR_CUES: dict[str, tuple[str, ...]] = {
    "situation": (
        "وقتی",
        "یک بار",
        "یه بار",
        "زمانی که",
        "در پروژه",
        "توی پروژه",
        "در شرکت",
        "قبلی",
        "اون موقع",
        "موقعیت",
        "مشکل",
        "مسئله",
        "when ",
        "once ",
        "at my previous",
        "at my last",
        "the situation",
        "we had",
        "there was",
        "during",
        "our team",
        "my team",
    ),
    "task": (
        "وظیفه",
        "مسئول",
        "هدف",
        "باید",
        "قرار بود",
        "نیاز بود",
        "مأموریت",
        "task",
        "goal",
        "responsible",
        "needed to",
        "had to",
        "my role",
        "i was asked",
        "the objective",
    ),
    "action": (
        "کردم",
        "دادم",
        "نوشتم",
        "ساختم",
        "گرفتم",
        "رفتم",
        "زدم",
        "پیاده",
        "تصمیم گرفتم",
        "شروع کردم",
        "i did",
        "i built",
        "i wrote",
        "i decided",
        "i started",
        "i created",
        "i led",
        "i fixed",
        "i called",
        "i checked",
        "i analysed",
        "i analyzed",
        "i implemented",
        "i organised",
        "i set up",
    ),
    "result": (
        "نتیجه",
        "در نهایت",
        "باعث شد",
        "کاهش",
        "افزایش",
        "بهتر شد",
        "حل شد",
        "موفق",
        "نهایتاً",
        "result",
        "outcome",
        "as a result",
        "in the end",
        "increased",
        "reduced",
        "improved",
        "saved",
        "resolved",
        "delivered",
        "shipped",
        "the impact",
    ),
}

FILLER_PHRASES = (
    "اممم",
    "ام ",
    "اِ ",
    "خب ",
    "یعنی ",
    "um ",
    "uh ",
    "you know",
    "kind of",
    "sort of",
)


@dataclass(frozen=True, slots=True)
class StarCoverage:
    situation: bool
    task: bool
    action: bool
    result: bool
    has_number: bool
    words: int

    @property
    def covered(self) -> int:
        return sum((self.situation, self.task, self.action, self.result))

    def missing(self) -> list[str]:
        return [k for k in ("situation", "task", "action", "result") if not getattr(self, k)]

    def as_dict(self) -> dict[str, bool | int]:
        return {
            "situation": self.situation,
            "task": self.task,
            "action": self.action,
            "result": self.result,
            "has_number": self.has_number,
            "words": self.words,
        }


def words(text: str) -> list[str]:
    return _WORD.findall(normalize_text(text))


def word_count(text: str) -> int:
    return len(words(text))


def sentences(text: str) -> list[str]:
    parts = [
        p.strip() for p in _SENTENCE.split(normalize_text(text).replace("\n", ". ")) if p.strip()
    ]
    return [p for p in parts if len(words(p)) >= 2]


def star_coverage(text: str) -> StarCoverage:
    lowered = to_latin_digits(normalize_text(text)).casefold() + " "
    found = {k: any(cue in lowered for cue in cues) for k, cues in STAR_CUES.items()}
    return StarCoverage(
        situation=found["situation"],
        task=found["task"],
        action=found["action"],
        result=found["result"],
        has_number=bool(_NUMBER.search(to_latin_digits(text)))
        and any(c.isdigit() for c in to_latin_digits(text)),
        words=word_count(text),
    )


def keywords(text: str, minimum: int = 3) -> set[str]:
    """Content words of a rubric criterion or a question, for overlap with an answer."""
    stop = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "your",
        "about",
        "what",
        "how",
        "was",
        "were",
        "have",
        "has",
        "had",
        "when",
        "you",
        "can",
        "will",
        "their",
        "they",
        "them",
        "های",
        "این",
        "آن",
        "برای",
        "که",
        "را",
        "با",
        "از",
        "در",
        "به",
        "یک",
        "است",
        "بود",
        "شد",
        "کرد",
        "خود",
        "هم",
        "تا",
        "یا",
        "ولی",
        "اما",
        "چه",
        "چطور",
        "کدام",
        "مورد",
    }
    return {
        w.casefold()
        for w in words(to_latin_digits(text))
        if len(w) >= minimum and w.casefold() not in stop
    }


def overlap(answer: str, criterion: str) -> float:
    """Share of the criterion's content words that appear in the answer (0..1)."""
    wanted = keywords(criterion)
    if not wanted:
        return 0.0
    have = keywords(answer, minimum=2)
    stems = {w[:4] for w in have}
    hits = sum(1 for w in wanted if w in have or w[:4] in stems)
    return hits / len(wanted)
