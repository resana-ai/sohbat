"""Demo people for standalone runs with the fake Platform (``SOHBAT_PLATFORM_MODE=fake``).

Names and organisations are fictional.
"""

from sohbat_api.platform.models import Entitlements

ORGS: dict[str, str] = {"org_demo": "فروشگاه اینترنتی نمونه"}

PERSONAS: dict[str, dict[str, set[str]]] = {
    "admin": {"org_demo": {"owner", "admin"}},
    "recruiter": {"org_demo": {"recruiter"}},
    "manager": {"org_demo": {"hiring_manager"}},
    "interviewer": {"org_demo": {"interviewer"}},
    "viewer": {"org_demo": {"viewer"}},
    "member": {"org_demo": {"member"}},
    "ops": {"product:sohbat": {"ops"}},
}

NAMES: dict[str, str] = {
    "admin": "مهسا احمدی",
    "recruiter": "مریم رضایی",
    "manager": "حمید کاظمی",
    "interviewer": "سینا نوری",
    "viewer": "پریا شریفی",
    "member": "رضا کریمی",
    "ops": "تیم عملیات",
}

ENTITLEMENTS = Entitlements(
    plan="team",
    limits={
        "ai_interviews": 100,
        "interview_seats": 5,
        "active_kits": 25,
        "invite_rows": 500,
        "practice_sessions": 60,
    },
    features=["api", "mcp", "reports", "live_assistant", "async_mode"],
)
