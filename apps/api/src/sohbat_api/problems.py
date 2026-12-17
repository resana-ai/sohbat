"""Sohbat's RFC 9457 problem types (spec §6 "کدهای خطا") with fa/en titles.

``type`` is ``https://sohbat.resana.ai/problems/<slug>``; ``code`` is the slug with underscores.
Titles are short and plain for a candidate on a phone; ``detail`` carries the specific reason.
"""

from typing import Any

from sohbat_api.errors import Problem
from sohbat_api.i18n import register_titles

TITLES: dict[str, dict[str, str]] = {
    "invitation-expired": {
        "fa": "مهلت این مصاحبه تمام شده است",
        "en": "This interview's deadline has passed",
    },
    "invitation-revoked": {"fa": "این دعوت باطل شده است", "en": "This invitation was withdrawn"},
    "invitation-not-found": {"fa": "این لینک معتبر نیست", "en": "This link is not valid"},
    "disclosure-not-confirmed": {
        "fa": "ابتدا باید اعلام استفاده از هوش مصنوعی را تأیید کنید",
        "en": "Confirm that this interview is run by an AI first",
    },
    "session-already-completed": {
        "fa": "این جلسه تمام شده است",
        "en": "This session is already finished",
    },
    "session-active-elsewhere": {
        "fa": "این جلسه روی دستگاه دیگری باز شده است",
        "en": "This session was opened on another device",
    },
    "resume-limit-reached": {
        "fa": "بیش از دو بار نمی‌شود جلسه را ادامه داد",
        "en": "A session can be resumed at most twice",
    },
    "kit-version-changed": {
        "en": "This scorecard changed. Select the published version again.",
        "fa": "نسخهٔ فرم ارزیابی تغییر کرده است. نسخهٔ منتشرشده را دوباره انتخاب کنید.",
    },
    "kit-not-published": {
        "fa": "این Kit هنوز منتشر نشده است",
        "en": "This kit is not published yet",
    },
    "kit-locked": {
        "fa": "این قالب منتشر شده و عوض نمی‌شود؛ یک نسخه‌ی جدید بسازید",
        "en": "A published kit cannot be edited",
    },
    "lint-blocking-issues": {
        "fa": "سؤالی با مشکل انصاف یا قانون دارد؛ پیش از انتشار اصلاحش کنید",
        "en": "A question has a fairness or legal problem; fix it before publishing",
    },
    "kit-incomplete": {"fa": "Kit هنوز کامل نیست", "en": "The kit is not complete yet"},
    "recording-unavailable": {
        "fa": "صوتی برای پخش وجود ندارد",
        "en": "There is no recording to play",
    },
    "review-not-allowed": {
        "fa": "نقش شما اجازه‌ی این جلسه را نمی‌دهد",
        "en": "Your role cannot see this session",
    },
    "upload-incomplete": {
        "fa": "آپلود پاسخ‌ها هنوز کامل نشده است",
        "en": "Some answers are still uploading",
    },
    "quota-exceeded": {"fa": "سهمیه یا سقف هزینه تمام شده است", "en": "Quota or spend cap reached"},
    "media-capacity": {
        "fa": "ظرفیت مصاحبه‌گر پر است؛ کمی بعد یا با حالت متنی",
        "en": "Interviewer capacity is full",
    },
    "interview-closed": {
        "fa": "این دور مصاحبه بسته شده است",
        "en": "This interview round is closed",
    },
    "duplicate-invitation": {
        "fa": "این فرد قبلاً در این دور دعوت شده است",
        "en": "Already invited to this round",
    },
    "invalid-transition": {
        "fa": "این کار در وضعیت فعلی ممکن نیست",
        "en": "Not allowed in the current status",
    },
    "human-action-required": {
        "fa": "این کار را فقط خود فرد می‌تواند انجام دهد",
        "en": "A person must do this",
    },
    "otp-invalid": {"fa": "کد تأیید درست نیست یا منقضی شده", "en": "Invalid or expired code"},
    "mode-not-allowed": {
        "fa": "این حالت برای این مصاحبه مجاز نیست",
        "en": "This mode is not allowed here",
    },
    "consent-required": {"fa": "برای این کار رضایت لازم است", "en": "Consent is required"},
    "consent-missing": {
        "fa": "همه‌ی شرکت‌کنندگان هنوز رضایت نداده‌اند",
        "en": "Not everyone has consented yet",
    },
    "link-rotated": {"fa": "این لینک عمومی دیگر معتبر نیست", "en": "This public link was replaced"},
    "link-capacity": {
        "fa": "ظرفیت این لینک پر شده است",
        "en": "This public link has reached its limit",
    },
    "deletion-pending": {
        "fa": "درخواست حذف قبلاً ثبت شده است",
        "en": "A deletion request is already pending",
    },
    "review-window-closed": {
        "fa": "مهلت درخواست بررسی دوباره گذشته است",
        "en": "The window to ask for a review has passed",
    },
    "not-enough-people": {
        "fa": "برای حفظ ناشناسی، حداقل ۲۰ نفر لازم است",
        "en": "At least 20 people are needed to protect anonymity",
    },
    "too-many-sessions": {
        "fa": "در هر مقایسه حداکثر پنج جلسه",
        "en": "Compare at most five sessions",
    },
    "csv-invalid": {"fa": "فایل CSV معتبر نیست", "en": "The CSV file is not valid"},
    "preview-only": {"fa": "این جلسه‌ی آزمایشی است", "en": "This is a preview session"},
    "tavan-unavailable": {
        "fa": "محیط کدنویسی در دسترس نیست",
        "en": "The coding sandbox is not available",
    },
}
register_titles(TITLES)


def not_found(what: str = "Not found") -> Problem:
    return Problem(404, "not-found", what)


def invalid_transition(current: str, target: str, **extra: Any) -> Problem:
    return Problem(
        409,
        "invalid-transition",
        "Not allowed in the current status",
        f"{current} → {target}",
        current=current,
        target=target,
        **extra,
    )


def human_required() -> Problem:
    return Problem(403, "human-action-required", "A person must do this", requires_human=True)
