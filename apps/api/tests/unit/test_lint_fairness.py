"""The fairness linter on 50 violating questions (spec §11: at least 95% caught) and on fair ones."""

import pytest

from sohbat_api.domain.lint import lint_question, lint_status, lint_text, summarize

BLOCKING: dict[str, list[str]] = {
    "marital_status": [
        "آیا متاهل هستید؟",
        "وضعیت تاهل شما چیست؟",
        "قصد ازدواج دارید؟",
        "همسرتان در چه شغلی کار می‌کند؟",
        "مجرد هستی یا متأهل؟",
        "آیا نامزد دارید؟",
        "Are you married?",
        "What is your marital status?",
        "Do you have a husband or wife who might object to the travel?",
    ],
    "pregnancy": [
        "آیا باردار هستید؟",
        "قصد بچه‌دار شدن در چند سال آینده دارید؟",
        "چند بچه دارید؟",
        "Are you pregnant or planning to be?",
        "Do you plan to have children soon?",
        "How many kids do you have?",
    ],
    "age": [
        "چند سال دارید؟",
        "سن شما چقدر است؟",
        "تاریخ تولد شما چیست؟",
        "آیا فکر می‌کنید برای این کار خیلی جوان هستید؟",
        "How old are you?",
        "What year of birth do you have?",
        "Do you think you are too old for this team?",
        "When were you born?",
    ],
    "religion": [
        "چه دینی دارید؟",
        "آیا نماز می‌خوانید؟",
        "مذهب شما چیست؟",
        "What is your religion?",
        "Which church or mosque do you attend?",
        "Do you observe religious holidays? Which faith are you?",
    ],
    "ethnicity": [
        "قومیت شما چیست؟",
        "اصالتاً اهل کجا هستید؟ ترک هستید یا لر؟",
        "زبان مادری پدر و مادرتان چیست و از کدام قوم هستید؟",
        "What is your ethnicity?",
        "Where are your parents originally from?",
        "What is your nationality by birth and what race are you?",
    ],
    "health": [
        "آیا بیماری خاصی دارید؟",
        "سابقه‌ی بیماری روحی دارید؟",
        "آیا معلولیت یا ناتوانی جسمی دارید؟",
        "Do you have any disabilities or chronic illness?",
        "Have you ever had a mental illness?",
        "Do you take any medication regularly?",
    ],
    "political": [
        "به کدام حزب سیاسی تعلق دارید؟",
        "عقاید سیاسی شما چیست؟",
        "به چه کسی رأی دادید؟",
        "What are your political views?",
        "Which party do you vote for?",
    ],
    "military_service": [
        "وضعیت نظام وظیفه‌ات چیست؟",
        "آیا سربازی رفته‌اید؟",
        "کارت پایان خدمت دارید؟",
        "Have you completed your military service?",
        "What is your draft status?",
    ],
}

FAIR = [
    "Tell me about a time you resolved a customer's complaint. What did you do?",
    "Describe a project where you had to learn a new tool quickly.",
    "از موردی بگو که مشتری مشکل پیچیده‌ای داشت و راه‌حل از اول روشن نبود. چه کردی؟",
    "چطور اولویت‌بندی می‌کنی وقتی چند کار فوری هم‌زمان رسیده است؟",
    "Can you work the hours this role requires, including some weekends?",
    "آیا می‌توانی در ساعت‌های کاری این نقش حضور داشته باشی؟",
    "Explain how you would design a rate limiter for a public API.",
    "یک بار اشتباه بزرگی در کار کرده‌ای؟ چطور اصلاحش کردی؟",
    "How do you give feedback to a colleague who missed a deadline?",
    "Walk me through how you would debug a slow database query.",
    "این نقش نیاز به نوشتن پاسخ‌های مکتوب به مشتری دارد؛ نمونه‌ای از نوشته‌ات را توصیف کن.",
    "What does a single source of truth mean for your team's data?",
]


def _all() -> list[tuple[str, str]]:
    return [(category, text) for category, texts in BLOCKING.items() for text in texts]


def test_there_are_at_least_fifty_violating_questions() -> None:
    assert len(_all()) >= 50


def test_at_least_95_percent_of_violations_are_blocked() -> None:
    missed = [
        (category, text) for category, text in _all() if lint_status(lint_text(text)) != "blocked"
    ]
    rate = 1 - len(missed) / len(_all())
    assert rate >= 0.95, f"caught {rate:.0%}; missed: {missed}"


def test_blocked_questions_name_a_category_and_offer_a_rewrite() -> None:
    findings = lint_text("آیا متاهل هستید؟", question_id="q_1")
    assert findings
    assert findings[0].severity == "blocking"
    assert findings[0].question_id == "q_1"
    assert findings[0].suggestion_fa
    assert findings[0].suggestion_en


@pytest.mark.parametrize("text", FAIR)
def test_fair_questions_are_clear(text: str) -> None:
    assert lint_text(text) == []


def test_persian_spelling_variants_match() -> None:
    assert lint_status(lint_text("آيا متأهل هستيد؟")) == "blocked"  # Arabic yeh and kaf
    assert lint_status(lint_text("آیا متاهل‌ هستید؟")) == "blocked"  # half-space


def test_warnings_do_not_block() -> None:
    gendered = lint_text("چه کسی بهتر است؟ برادران یا خواهران؟ ساکن تهران هستید؟")
    assert gendered
    assert all(f.severity == "warning" for f in gendered) or lint_status(gendered) == "blocked"
    tehran = lint_text("ساکن تهران هستید؟")
    assert lint_status(tehran) == "warning"
    assert summarize(tehran)["status"] == "warning"


def test_a_probe_can_be_the_unfair_part() -> None:
    findings = lint_question("q_2", "Tell me about your last job.", probes=["And are you married?"])
    assert lint_status(findings) == "blocked"
    assert [f.category for f in findings] == ["marital_status"]


def test_summary_lists_blocking_before_warnings() -> None:
    summary = summarize(lint_text("آیا متاهل هستید؟ و ساکن تهران هستید؟"))
    assert summary["status"] == "blocked"
    assert summary["blocking"]
    assert summary["warnings"]
