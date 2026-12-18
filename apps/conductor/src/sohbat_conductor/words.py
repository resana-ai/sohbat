"""What the interviewer says, in Persian and English. Short, plain, never a promise."""

SAY: dict[str, dict[str, str]] = {
    "fa": {
        "greeting": "سلام! من مصاحبه‌گر هوش مصنوعی هستم. ",
        "first": "اولین سؤال:",
        "next_question": "سؤال بعدی:",
        "repeat": "بله، دوباره می‌پرسم:",
        "time_warning": "حدود ۳۰ ثانیه برای این سؤال باقی مانده؛ می‌توانی جمع‌بندی کنی، ولی عجله لازم نیست.",
        "silence": "می‌خواهی به سؤال بعد برویم؟ اگر می‌خواهی ادامه بدهی، همین‌جا بگو.",
        "skip_ok": "باشه، می‌رویم سؤال بعد.",
        "company_unknown": "این را من نمی‌دانم؛ از ریکروتر بپرس. حالا برگردیم به سؤال:",
        "company_prefix": "درباره‌ی شرکت این را می‌دانم: ",
        "back_to_question": "حالا برگردیم به سؤال:",
        "pay_legal": "درباره‌ی حقوق، قرارداد و حقوق قانونی نمی‌توانم پاسخ بدهم؛ این را با ریکروتر در میان بگذار. برگردیم به سؤال:",
        "outcome": "من نمی‌توانم درباره‌ی نتیجه چیزی بگویم یا قولی بدهم؛ گزارش را یک انسان بازبینی می‌کند و تصمیم با اوست. برگردیم به سؤال:",
        "abuse": "بیا با آرامش به سؤال برگردیم:",
        "break": "یک مکث کوتاه؛ هر وقت آماده بودی «ادامه» را بزن تا سؤال بعد را بپرسم.",
        "empty": "پاسخی نشنیدم؛ هر وقت آماده بودی بگو یا بنویس.",
        "closing": "ممنون! مصاحبه تمام شد. پاسخ‌های تو برای تهیه‌ی گزارشی استفاده می‌شود که یک انسان بازبینی می‌کند؛ هیچ تصمیم خودکاری گرفته نمی‌شود.",
        "closing_practice": "ممنون! تمرین تمام شد. بازخورد پاسخ‌هایت تا چند دقیقه‌ی دیگر آماده می‌شود.",
        "stopped": "مصاحبه متوقف شد. ممنون از وقتی که گذاشتی.",
        "resumed": "برگشتیم! از همان سؤال ادامه می‌دهیم:",
        "reconnecting": "ارتباط قطع شد؛ پاسخ‌هایت حفظ شده‌اند.",
    },
    "en": {
        "greeting": "Hello! I am an AI interviewer. ",
        "first": "First question:",
        "next_question": "Next question:",
        "repeat": "Of course, here it is again:",
        "time_warning": "About 30 seconds are left for this question; feel free to wrap up, there is no rush.",
        "silence": "Would you like to move on to the next question? If you want to continue, just say so.",
        "skip_ok": "Alright, moving on.",
        "company_unknown": "I do not know that; please ask the recruiter. Back to the question:",
        "company_prefix": "About the company, this is what I know: ",
        "back_to_question": "Let's get back to the question:",
        "pay_legal": "I cannot answer about pay, contracts or legal rights; please raise it with the recruiter. Back to the question:",
        "outcome": "I cannot say anything about the result or promise anything; a person reviews the report and decides. Back to the question:",
        "abuse": "Let's calmly get back to the question:",
        "break": 'A short pause. Press "Continue" whenever you are ready for the next question.',
        "empty": "I did not hear an answer; say or type it when you are ready.",
        "closing": "Thank you! The interview is over. Your answers are used to prepare a report that a person reviews; no decision is made automatically.",
        "closing_practice": "Thank you! The practice is over. Feedback on your answers will be ready in a few minutes.",
        "stopped": "The interview was stopped. Thank you for your time.",
        "resumed": "We are back! Continuing from the same question:",
        "reconnecting": "The connection dropped; your answers are kept.",
    },
}


def t(language: str, key: str) -> str:
    return SAY["en" if language == "en" else "fa"][key]
