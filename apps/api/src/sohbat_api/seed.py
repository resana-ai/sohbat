"""Fictional demo data through the public API (``python -m sohbat_api.seed``; ``make seed-demo``).

It signs in nowhere and invents no records: with a token of a person who belongs to an organisation
(``SEED_TOKEN``, see ``scripts/dev_token.py``) it makes a kit from the customer-support template,
publishes it, opens a round, invites three fictional candidates by link and lets two of them take
the interview in Persian through the room API, with the real interviewer and evaluator answering.
Run it twice and it adds a second round: it is a demo, not a migration.
"""

import os
import sys
import time
import uuid
from typing import Any

import httpx

API = os.environ.get("SEED_API_URL", "http://localhost:8800")
ORG = os.environ.get("SEED_ORG", "")
ANSWERS = [
    "اول سفارش رو توی پنل چک کردم، دیدم انبار ثبتش نکرده. به انبار زنگ زدم و همون روز ارسال شد؛ شکایت‌ها هم بعدش ده درصد کم شد.",
    "یک بار مشتری خیلی عصبانی بود. گذاشتم حرفش تموم بشه، گفتم متوجه ناراحتیش هستم و بعد پیشنهاد استرداد دادم؛ در نهایت ماند و تشکر کرد.",
    "می‌نویسم: سفارش شما در حال بررسی است و امروز خبر می‌دهم. بعد وضعیت را چک می‌کنم و با نتیجه دوباره می‌نویسم.",
    "یک بار در استرداد پول اشتباه کردم. همان روز به سرپرستم گفتم و درستش کردم؛ حالا دو بار مبلغ را چک می‌کنم.",
    "من تا بسته شدن پرونده پیگیر می‌مانم، یادداشت می‌گذارم برای نفر بعدی و فردایش با مشتری تماس می‌گیرم.",
]


def take(token: str) -> None:
    """One candidate, in Persian, through the same API the room uses (the interviewer is the real one)."""
    with httpx.Client(base_url=API, timeout=30) as room:
        room.get(f"/v1/room/{token}").raise_for_status()
        room.post(
            f"/v1/room/{token}/consents", json={"ai_disclosure": True, "recording": False}
        ).raise_for_status()
        joined = room.post(
            f"/v1/room/{token}/join", json={"mode": "text", "device_id": "seed"}
        ).json()
        sid, auth = joined["session_id"], {"Authorization": f"Bearer {joined['session_token']}"}
        cursor, answered, deadline = "0-0", 0, time.time() + 240
        while time.time() < deadline and answered < len(ANSWERS):
            got = room.get(
                f"/v1/sessions/{sid}/events",
                params={"after": cursor, "wait": 10},
                headers=auth,
                timeout=40,
            ).json()
            cursor = got["cursor"]
            if any(e.get("type") == "end" for e in got["events"]):
                break
            if any(e.get("role") in {"question", "probe"} for e in got["events"]):
                room.post(
                    f"/v1/sessions/{sid}/text-turns",
                    json={"kind": "answer", "text": ANSWERS[answered % len(ANSWERS)]},
                    headers=auth,
                ).raise_for_status()
                answered += 1
        room.post(f"/v1/sessions/{sid}/end", json={"reason": "finished"}, headers=auth)
        print("interview taken:", sid, "answers", answered)


def main() -> int:
    token = os.environ.get("SEED_TOKEN")
    if not token:
        print("SEED_TOKEN is required (uv run python scripts/dev_token.py)", file=sys.stderr)
        return 2
    headers = {"Authorization": f"Bearer {token}", **({"X-Resana-Org": ORG} if ORG else {})}
    with httpx.Client(base_url=API, headers=headers, timeout=30) as http:

        def post(
            path: str, body: dict[str, Any] | None = None, expect: int = 201
        ) -> dict[str, Any]:
            response = http.post(
                path, json=body or {}, headers={"Idempotency-Key": str(uuid.uuid4())}
            )
            if response.status_code != expect and response.status_code != 200:
                raise SystemExit(f"{path}: {response.status_code} {response.text[:300]}")
            return response.json() if response.content else {}

        kit = post(
            "/v1/kits",
            {
                "title": "کارشناس پشتیبانی مشتری",
                "template_id": "customer_support",
                "language": "fa",
            },
        )
        post(f"/v1/kits/{kit['id']}/publish", expect=200)
        interview = post(
            "/v1/interviews",
            {
                "kit_id": kit["id"],
                "title": "دور اول — پشتیبانی",
                "company_name": "دیجی‌ناو",
                "alt_path_contact": "hr@diginow.example",
                "public_link": True,
            },
        )
        link = http.get(f"/v1/interviews/{interview['id']}").json()["public_link"]["url"]
        print("round", interview["id"], "public link", link)
        for number, (name, phone) in enumerate(
            (
                ("مهدی رضایی", "09121110001"),
                ("زهرا کریمی", "09121110002"),
                ("بی‌نام نمونه", "09121110003"),
            )
        ):
            invited = http.post(
                f"/v1/interviews/{interview['id']}/invitations",
                json={
                    "channel": "link",
                    "candidates": [
                        {"name": name, "phone": phone, "external_ref": f"demo:{number + 1}"}
                    ],
                },
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).json()
            item = invited["items"][0]
            link_token = str(item["link"]).rsplit("/", 1)[1]
            print("invited", item["id"], item["link"])
            if number < 2:  # the third stays unopened, so the list shows every status
                take(link_token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
