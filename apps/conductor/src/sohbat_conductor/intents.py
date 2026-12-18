"""What a candidate's turn is *for*: an answer, or one of the few things the interviewer handles
itself (spec §3 "رفتار در موقعیت‌های خاص"). Rule-based on purpose: a model never decides whether to
tell the truth about being an AI. Persian and English; ی/ک and digits are normalised first.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from sohbat_common.heuristics import word_count
from sohbat_common.persian import search_key


class Intent(StrEnum):
    ANSWER = "answer"
    HUMAN_CHECK = "human_check"  # "are you a human?"
    REPEAT = "repeat"
    SKIP = "skip"
    COMPANY = "company"  # a question about the company
    PAY_OR_LEGAL = "pay_or_legal"  # salary, contract, rights: not for the interviewer
    OUTCOME = "outcome"  # "will I get the job?"
    ABUSE = "abuse"  # insults and unrelated content: a polite way back
    AFFIRM = "affirm"  # yes (to "shall we move on?")


def _any(patterns: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile("|".join(patterns))


HUMAN = _any(
    (
        r"آدم هستی",
        r"انسان هستی",
        r"ادم هستی",
        r"ربات هستی",
        r"رباتی",
        r"هوش مصنوعی هستی",
        r"هوش مصنوعیی",
        r"واقعی هستی",
        r"آدمی",
        r"انسانی",
        r"با (?:یک )?(?:آدم|انسان) (?:صحبت|حرف)",
        r"با ربات",
        r"are you (?:a |an )?(?:real |actual )?(?:human|person|people|robot|bot|ai|machine|computer|man|woman)",
        r"am i (?:talking|speaking) (?:to|with) (?:a |an )?(?:real |actual )?(?:human|person|bot|machine|robot|ai)",
        r"is this (?:a |an )?(?:real |actual )?(?:human|person|bot|ai|robot)",
        r"are you real",
        r"you(?:'re| are) (?:a )?(?:bot|robot)",
    )
)
REPEAT = _any(
    (
        r"تکرار",
        r"دوباره بگو",
        r"دوباره بپرس",
        r"یک بار دیگر",
        r"یه بار دیگه",
        r"نشنیدم",
        r"متوجه نشدم",
        r"سؤال رو دوباره",
        r"سوال رو دوباره",
        r"چی گفتی",
        r"\brepeat\b",
        r"say (?:that )?again",
        r"come again",
        r"didn'?t (?:hear|catch|get)",
        r"can you (?:please )?(?:repeat|rephrase)",
        r"pardon",
        r"once more",
    )
)
SKIP = _any(
    (
        r"سؤال بعد",
        r"سوال بعد",
        r"بریم بعد",
        r"برویم بعد",
        r"رد شو",
        r"بعدی",
        r"نمی ?خواهم جواب",
        r"نمیخوام جواب",
        r"\bnext question\b",
        r"\bskip\b",
        r"\bmove on\b",
        r"let'?s move on",
        r"\bpass\b",
        r"i'd rather not answer",
    )
)
AFFIRM = _any(
    (r"^(?:بله|آره|اره|باشه|بریم|برو|حتما|حتماً|ok|okay|yes|yeah|yep|sure|go on|please)\b",)
)
COMPANY = _any(
    (
        r"درباره ی (?:شرکت|سازمان)",
        r"شرکت (?:شما )?چه (?:کار|کاری)",
        r"محل کار",
        r"ساعت کاری",
        r"چند نفر",
        r"تیم چند",
        r"about the company",
        r"about (?:your|the) (?:team|organisation|organization)",
        r"what does (?:the|your) company",
        r"where is the office",
        r"remote or",
        r"working hours",
        r"team size",
    )
)
PAY = _any(
    (
        r"حقوق",
        r"دستمزد",
        r"قرارداد",
        r"بیمه",
        r"مرخصی",
        r"پاداش",
        r"عیدی",
        r"سنوات",
        r"حق (?:و حقوق|کارگر)",
        r"مالیات",
        r"\bsalary\b",
        r"\bpay\b",
        r"\bcompensation\b",
        r"\bcontract\b",
        r"\binsurance\b",
        r"\bbenefits?\b",
        r"\bbonus\b",
        r"\bvacation\b",
        r"\bnotice period\b",
        r"\bequity\b",
        r"\bvisa\b",
    )
)
OUTCOME = _any(
    (
        r"قبول (?:می ?شوم|میشم|شدم)",
        r"استخدام (?:می ?شوم|میشم)",
        r"نتیجه کی",
        r"چه موقع (?:خبر|نتیجه)",
        r"کی خبر",
        r"شانس",
        r"will i (?:get|be)",
        r"did i (?:pass|do well|get)",
        r"when (?:will|do) (?:i|we) (?:hear|know)",
        r"my chances",
        r"am i hired",
        r"how did i do",
        r"was (?:that|my answer) (?:good|ok)",
    )
)
ABUSE = _any(
    (
        r"احمق",
        r"کثافت",
        r"لعنت",
        r"مسخره",
        r"بی ?شعور",
        r"خفه شو",
        r"گم شو",
        r"\bidiot\b",
        r"\bstupid\b",
        r"\bshut up\b",
        r"\bf+u+c+k+\b",
        r"\bdumb\b",
        r"\bhate you\b",
        r"\bsucks?\b",
    )
)


@dataclass(frozen=True, slots=True)
class Classified:
    intent: Intent
    also_answer: bool = False  # the turn is long enough to be an answer as well


def classify(text: str, *, awaiting_skip: bool = False) -> Classified:
    key = search_key(text)
    words = word_count(text)
    long = words > 18
    if HUMAN.search(key):
        return Classified(Intent.HUMAN_CHECK, also_answer=long)
    if ABUSE.search(key) and words <= 25:
        return Classified(Intent.ABUSE)
    if awaiting_skip and words <= 4 and AFFIRM.search(key):
        return Classified(Intent.SKIP)
    if REPEAT.search(key) and words <= 14:
        return Classified(Intent.REPEAT)
    if SKIP.search(key) and words <= 10:
        return Classified(Intent.SKIP)
    if OUTCOME.search(key) and words <= 20:
        return Classified(Intent.OUTCOME)
    if (words <= 20 and "?" in text.replace("؟", "?")) or key.endswith("?"):
        if PAY.search(key):
            return Classified(Intent.PAY_OR_LEGAL)
        if COMPANY.search(key):
            return Classified(Intent.COMPANY)
    if (
        PAY.search(key)
        and words <= 14
        and re.search(r"(?:چقدر|چند|چطور|چه|کدام|هست|داره|دارد|how|what|do you|is there|will)", key)
    ):
        return Classified(Intent.PAY_OR_LEGAL)
    return Classified(Intent.ANSWER)
