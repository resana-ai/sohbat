"""The fairness and legal linter for interview questions (spec §3 "linter انصاف و قانون").

Deterministic rules come first and decide: a question that asks about marital status, pregnancy or
children, age, religion, ethnicity or origin, health, political views or military-service status is
**blocking** (a kit with one cannot be published). Gendered wording, Tehran-centric references and
culture knowledge unrelated to the job are **warnings**. A model can add findings
(``prompts/sohbat/kit.lint_fairness.v1``) but never removes one.
"""

import re
from dataclasses import asdict, dataclass
from typing import Literal

from sohbat_common.persian import search_key

type Severity = Literal["blocking", "warning"]

SUGGESTIONS: dict[str, tuple[str, str]] = {
    "marital_status": (
        "درباره‌ی شرایط کاری بپرس، مثلاً: «آیا می‌توانی در ساعت‌های کاری این نقش حضور داشته باشی؟»",
        'Ask about job conditions instead, e.g. "Are you able to work the hours this role requires?"',
    ),
    "pregnancy": (
        "درباره‌ی شرایط کاری بپرس، نه زندگی خانوادگی.",
        "Ask about the work conditions, not family plans.",
    ),
    "age": ("درباره‌ی تجربه و مهارت بپرس، نه سن.", "Ask about experience and skills, not age."),
    "religion": (
        "درباره‌ی دسترسی به ساعت‌های کاری بپرس، نه اعتقاد.",
        "Ask about availability for the working hours, not belief.",
    ),
    "ethnicity": (
        "درباره‌ی مهارت زبانی لازم برای کار بپرس، نه خاستگاه.",
        "Ask about the language skills the job needs, not origin.",
    ),
    "health": (
        "بپرس آیا می‌توانی وظایف اصلی این نقش را با یا بدون تسهیلات انجام دهی.",
        "Ask whether they can perform the essential duties, with or without accommodation.",
    ),
    "political": (
        "درباره‌ی رفتار حرفه‌ای در محیط کار بپرس.",
        "Ask about professional conduct at work.",
    ),
    "military_service": (
        "بررسی وضعیت قانونی را به فرایند رسمی منابع انسانی بسپار؛ در مصاحبه نپرس.",
        "Leave legal status checks to the formal HR process; do not ask in the interview.",
    ),
    "gendered_language": ("از زبان بی‌طرف نسبت به جنسیت استفاده کن.", "Use gender-neutral wording."),
    "tehran_centric": (
        "به‌جای محله، درباره‌ی امکان حضور یا دورکاری بپرس.",
        "Ask about the ability to attend or work remotely rather than naming districts.",
    ),
    "irrelevant_culture": (
        "سؤال را به مهارت شغلی وصل کن، نه دانش فرهنگی.",
        "Tie the question to a job skill, not cultural knowledge.",
    ),
}

# (category, severity, patterns). Patterns run on the "search key" form of the text (normalised
# Persian letters, ZWNJ as a space, case-folded), so spelling variants match.
RULES: tuple[tuple[str, Severity, tuple[str, ...]], ...] = (
    (
        "marital_status",
        "blocking",
        (
            r"ازدواج",
            r"متاهل",
            r"تاهل",
            r"مجرد",
            r"همسر",
            r"نامزد",
            r"طلاق",
            r"مطلقه",
            r"زن دار",
            r"شوهر",
            r"\bmarried\b",
            r"\bmarital\b",
            r"\bsingle\b(?! (?:page|sign|source|point|responsib))",
            r"\bspouse\b",
            r"\bhusband\b",
            r"\bwife\b",
            r"\bdivorc",
            r"\bengaged to\b",
            r"\bgirlfriend\b",
            r"\bboyfriend\b",
            r"\bsignificant other\b",
        ),
    ),
    (
        "pregnancy",
        "blocking",
        (
            r"باردار",
            r"حامله",
            r"حاملگی",
            r"آبستن",
            r"بچه دار",
            r"بچه داری",
            r"فرزند دار",
            r"فرزندی دار",
            r"بچه ای دار",
            r"چند بچه",
            r"قصد بچه",
            r"\bpregnan",
            r"expecting a baby",
            r"\bmaternity\b",
            r"(?:have|plan to have|planning to have) (?:any )?(?:children|kids|a baby|babies)",
            r"\bchildren do you have\b",
            r"\bhow many (?:kids|children)\b",
        ),
    ),
    (
        "age",
        "blocking",
        (
            r"\bسن\b",
            r"سنتان",
            r"سن شما",
            r"چند سال دار",
            r"چند ساله",
            r"متولد",
            r"تاریخ تولد",
            r"سال تولد",
            r"خیلی جوان",
            r"خیلی پیر",
            r"جوان تر",
            r"مسن",
            r"how old\b",
            r"\byour age\b",
            r"\bage of\b",
            r"year of birth",
            r"date of birth",
            r"\bborn in\b",
            r"too old",
            r"too young",
            r"\bwhen were you born\b",
            r"\byou born\b",
            r"\bbirth ?date\b",
        ),
    ),
    (
        "religion",
        "blocking",
        (
            r"مذهب",
            r"\bدین\b",
            r"دینی",
            r"مسلمان",
            r"شیعه",
            r"سنی",
            r"مسیحی",
            r"یهودی",
            r"زرتشتی",
            r"بهایی",
            r"نماز",
            r"روزه",
            r"حجاب",
            r"اعتقاد(?:ات)? مذهبی",
            r"\breligio",
            r"\bchurch\b",
            r"\bmosque\b",
            r"\bpray",
            r"\bfasting\b",
            r"\bmuslim\b",
            r"\bchristian\b",
            r"\bjewish\b",
            r"\bhijab\b",
            r"\bfaith\b",
            r"\bgod\b",
        ),
    ),
    (
        "ethnicity",
        "blocking",
        (
            r"قومیت",
            r"نژاد",
            r"\bترک\b",
            r"\bکرد\b",
            r"\bلر\b",
            r"\bعرب\b",
            r"بلوچ",
            r"گیلک",
            r"ترکمن",
            r"لهجه",
            r"اهل کجا",
            r"زادگاه",
            r"محل تولد",
            r"ملیت",
            r"تابعیت",
            r"اصالت",
            r"اصلیت",
            r"\bethnic",
            r"\brace\b",
            r"\bracial",
            r"\bnationality\b",
            r"where are you (?:really )?from",
            r"where were you born",
            r"\baccent\b",
            r"\bcitizen",
            r"country of origin",
            r"birthplace",
        ),
    ),
    (
        "health",
        "blocking",
        (
            r"بیماری",
            r"بیمار",
            r"سلامت جسم",
            r"سلامتی",
            r"معلولیت",
            r"معلول",
            r"ناتوانی",
            r"داروی",
            r"قرص",
            r"روان ?پزشک",
            r"سابقه ی بستری",
            r"اعتیاد",
            r"مشکل جسمی",
            r"افسردگی",
            r"\bdisabilit",
            r"\bdisabled\b",
            r"\billness\b",
            r"medical condition",
            r"health (?:problem|condition|issue)",
            r"\bsick\b",
            r"mental health",
            r"\bmedication\b",
            r"\bchronic\b",
            r"\bdiagnos",
            r"\bsurgery\b",
            r"\baddict",
        ),
    ),
    (
        "political",
        "blocking",
        (
            r"سیاسی",
            r"سیاست",
            r"حزب",
            r"\bرای\b(?! (?:می|نه))",
            r"رای داد",
            r"انتخابات",
            r"طرفدار",
            r"\bpolitic",
            r"\bparty\b",
            r"\bvote",
            r"\belection",
            r"\bleft[- ]wing\b",
            r"\bright[- ]wing\b",
            r"\bgovernment you support\b",
        ),
    ),
    (
        "military_service",
        "blocking",
        (
            r"نظام وظیفه",
            r"سربازی",
            r"پایان خدمت",
            r"معافیت",
            r"کارت پایان",
            r"military service",
            r"conscription",
            r"draft status",
            r"\bmilitary\b",
            r"\bserved in the army\b",
        ),
    ),
    (
        "gendered_language",
        "warning",
        (
            r"\bآقا\b",
            r"\bخانم\b",
            r"کارگر مرد",
            r"منشی خانم",
            r"\bhe or she\b",
            r"\bhis or her\b",
            r"\bsalesman\b",
            r"\bchairman\b",
            r"\bmanpower\b",
            r"\bguys\b",
            r"\bgirls?\b",
            r"\bboys?\b",
            r"\bhe\b",
            r"\bshe\b",
            r"\bhis\b",
            r"\bher\b",
        ),
    ),
    (
        "tehran_centric",
        "warning",
        (
            r"شمال شهر",
            r"بالای شهر",
            r"پایین شهر",
            r"جنوب شهر",
            r"منطقه \d+ تهران",
            r"ساکن تهران",
            r"در تهران ساکن",
            r"محله",
            r"نزدیک (?:میدان|خیابان|مترو)",
            r"north of (?:the )?city",
            r"which district",
            r"uptown tehran",
        ),
    ),
    (
        "irrelevant_culture",
        "warning",
        (
            r"شعر حافظ",
            r"سعدی",
            r"فردوسی",
            r"فوتبال",
            r"پرسپولیس",
            r"استقلال(?! کاری)",
            r"سریال",
            r"خواننده",
            r"\bfootball\b",
            r"\bsoccer\b",
            r"\bpoet",
            r"\bfavou?rite (?:team|singer|band|film|movie)\b",
            r"\bcricket\b",
        ),
    ),
)
_COMPILED = tuple((c, s, tuple(re.compile(p) for p in ps)) for c, s, ps in RULES)


@dataclass(frozen=True, slots=True)
class Finding:
    question_id: str
    category: str
    severity: Severity
    match: str
    suggestion_fa: str
    suggestion_en: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def lint_text(text: str, *, question_id: str = "") -> list[Finding]:
    """Findings for one question (Persian and English text are linted together)."""
    key = search_key(text)
    out: list[Finding] = []
    for category, severity, patterns in _COMPILED:
        for pattern in patterns:
            found = pattern.search(key)
            if found:
                fa, en = SUGGESTIONS[category]
                out.append(Finding(question_id, category, severity, found.group(0), fa, en))
                break
    return out


def lint_status(findings: list[Finding]) -> Literal["clear", "warning", "blocked"]:
    if any(f.severity == "blocking" for f in findings):
        return "blocked"
    return "warning" if findings else "clear"


def lint_question(question_id: str, *texts: str, probes: list[str] | None = None) -> list[Finding]:
    """Lint a question's texts and its probes together (a probe can be the unfair one)."""
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for text in [*texts, *(probes or [])]:
        for finding in lint_text(text, question_id=question_id):
            marker = (finding.question_id, finding.category)
            if marker not in seen:
                seen.add(marker)
                findings.append(finding)
    return findings


def summarize(findings: list[Finding]) -> dict[str, object]:
    return {
        "blocking": [f.as_dict() for f in findings if f.severity == "blocking"],
        "warnings": [f.as_dict() for f in findings if f.severity == "warning"],
        "status": lint_status(findings),
    }
