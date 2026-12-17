"""Words of the messages Sohbat sends (comms), in Persian and English. A message to a candidate
always says who is asking, how long it takes, the deadline and that the interviewer is an AI."""

from datetime import datetime

from sohbat_common.jalali import format_jalali


def invitation(
    *, language: str, company: str, title: str, minutes: int, deadline: datetime, link: str
) -> tuple[str, str]:
    when = format_jalali(deadline, language=language)
    if language == "en":
        subject = f"{company or 'An employer'} invites you to an AI interview"
        body = (
            f'{company or "An employer"} invites you to a {minutes}-minute interview for "{title}". '
            f"The interviewer is an AI; a person reviews the result and makes the decision. "
            f"Do it any time before {when}: {link}"
        )
        return subject, body
    subject = f"دعوت به مصاحبه‌ی هوش مصنوعی{' از ' + company if company else ''}"
    body = (
        f"{company or 'یک کارفرما'} شما را به مصاحبه‌ی {minutes} دقیقه‌ای «{title}» دعوت کرده است. "
        f"مصاحبه‌گر هوش مصنوعی است؛ نتیجه را یک انسان بررسی می‌کند و تصمیم با اوست. "
        f"تا {when} هر وقت خواستید انجام دهید: {link}"
    )
    return subject, body


def reminder(*, language: str, title: str, deadline: datetime, link: str) -> tuple[str, str]:
    when = format_jalali(deadline, language=language)
    if language == "en":
        return (
            "Your interview closes soon",
            f'Reminder: the interview "{title}" closes on {when}. {link}',
        )
    return "یادآوری مصاحبه", f"یادآوری: مهلت مصاحبه‌ی «{title}» تا {when} است. {link}"


def resume(*, language: str, title: str, deadline: datetime, link: str) -> tuple[str, str]:
    when = format_jalali(deadline, language=language)
    if language == "en":
        return (
            "Your interview was interrupted",
            f'The connection dropped. You can continue "{title}" from the same question until {when}: {link}',
        )
    return (
        "جلسه قطع شد",
        f"ارتباط قطع شد. می‌توانید مصاحبه‌ی «{title}» را تا {when} از همان سؤال ادامه دهید: {link}",
    )


def consent_link(*, language: str, company: str, link: str) -> tuple[str, str]:
    if language == "en":
        return (
            "Recording consent",
            f"{company or 'The interviewer'} would like to transcribe your interview with an AI assistant. Read what is recorded and say yes or no: {link}",
        )
    return (
        "اجازه برای نوشتن متن مصاحبه",
        f"{company or 'مصاحبه‌گر'} می‌خواهد دستیار هوش مصنوعی متن مصاحبه‌ی شما را بنویسد. توضیح را بخوانید و بگویید موافقید یا نه: {link}",
    )
