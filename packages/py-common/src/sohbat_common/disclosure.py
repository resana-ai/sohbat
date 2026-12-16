"""The words of the AI disclosure and the truthful answers (spec §10.1).

One place, so the room page the candidate confirms, the spoken opening of the conductor and the
answer to "are you a human?" can never drift apart. An organisation may *add* a notice to the
standard text; it can never remove or soften it (``compose``).
"""

DISCLOSURE: dict[str, str] = {
    "fa": (
        "شما با یک مصاحبه‌گر هوش مصنوعی صحبت می‌کنید؛ من یک انسان نیستم. "
        "پاسخ‌های شما برای تهیه‌ی گزارشی استفاده می‌شود که یک انسان آن را بازبینی می‌کند؛ "
        "هیچ تصمیمی درباره‌ی شما خودکار گرفته نمی‌شود. تصویر و چهره‌ی شما بررسی نمی‌شود و لحن یا "
        "احساس شما تحلیل نمی‌شود. هر وقت بخواهید می‌توانید مصاحبه را متوقف کنید یا مصاحبه با یک انسان بخواهید."
    ),
    "en": (
        "You are talking to an AI interviewer; I am not a human. "
        "Your answers are used to prepare a report that a person reviews; "
        "no decision about you is made automatically. Your face is not looked at and your tone or "
        "emotion is not analysed. You can stop at any time or ask for an interview with a person."
    ),
}

SHORT_BADGE: dict[str, str] = {"fa": "مصاحبه‌گر هوش مصنوعی", "en": "AI interviewer"}

HUMAN_QUESTION_ANSWER: dict[str, str] = {
    "fa": "نه، من انسان نیستم؛ من یک مصاحبه‌گر هوش مصنوعی هستم. تصمیم درباره‌ی شما را یک انسان می‌گیرد. اگر مصاحبه با یک انسان را ترجیح می‌دهید، می‌توانید همین حالا آن را بخواهید.",
    "en": "No, I am not a human; I am an AI interviewer. A person makes the decision about you. If you would rather be interviewed by a person, you can ask for that right now.",
}


def compose(language: str, org_notice: str = "") -> str:
    """The standard text, then the organisation's addition (never instead of it)."""
    base = DISCLOSURE["en" if language == "en" else "fa"]
    extra = org_notice.strip()
    return f"{base}\n\n{extra}" if extra else base
