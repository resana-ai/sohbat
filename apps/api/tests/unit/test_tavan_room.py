from datetime import UTC, datetime

import pytest

from sohbat_api.errors import Problem
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.sessions import Session
from sohbat_api.services import tavan
from sohbat_api.settings import Settings


@pytest.mark.anyio
async def test_code_is_limited_to_the_current_question_and_confirmed_room(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SOHBAT_TAVAN_ENABLED", "true")
    monkeypatch.setenv("SOHBAT_TAVAN_URL", "http://localhost:9876")
    monkeypatch.setenv("SOHBAT_PLATFORM_TOKEN_URL", "http://localhost:9875/oauth/token")
    config = Settings()
    kit = KitVersion(
        questions_json=[{"id": "one", "type": "technical"}, {"id": "two", "type": "general"}]
    )
    room = Session(interview_id="int_1", status="live", question_index=0, preview=False)
    assert tavan.available_questions(room, kit, config) == []
    room.disclosure_confirmed_at = datetime.now(UTC)
    assert tavan.available_questions(room, kit, config) == ["one"]
    with pytest.raises(Problem):
        await tavan.run(room, kit, config, "one", run_id="../other")
    with pytest.raises(Problem):
        await tavan.run(room, kit, config, "two", run_id="run_a")
    room.status = "completed"
    with pytest.raises(Problem):
        await tavan.run(room, kit, config, "one", run_id="run_a")
    room.preview = True
    assert tavan.available_questions(room, kit, config) == []
