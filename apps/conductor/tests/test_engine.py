from typing import Any

import pytest

from sohbat_common import disclosure
from sohbat_conductor.engine import Engine, Inbound, State, config_from_api, state_from_messages
from sohbat_conductor.testing import (
    ScriptedSelector,
    answer,
    make_config,
    make_question,
    says,
    stored,
)

pytestmark = pytest.mark.anyio

LONG = (
    "When our team had a failing release I was responsible for the fix. I checked the logs, called the "
    "warehouse and decided to roll back. As a result the problem was resolved the same day and orders "
    "dropped by 30 percent less late deliveries."
)


def test_starts_with_the_ai_disclosure_then_the_first_question(engine: Engine) -> None:
    actions = engine.start()
    out = says(actions)
    assert out[0]["kind"] == "disclosure"
    assert "AI interviewer" in out[0]["text"]
    assert out[0]["badge"] == "AI interviewer"
    assert out[1]["kind"] == "question"
    assert "Question number 1" in out[1]["text"]
    assert out[1]["index"] == 1
    assert out[1]["total"] == 3
    # the disclosure and the first question are both in the transcript
    kinds = [(s["speaker"], s["kind"]) for s in stored(actions)]
    assert kinds == [("ai", "system"), ("ai", "question")]


def test_questions_are_asked_in_kit_order_for_everyone() -> None:
    import asyncio

    async def run() -> list[str]:
        engine = Engine(make_config(), ScriptedSelector())
        engine.start()
        asked = ["q_1"]
        for _ in range(2):
            actions = await engine.handle(answer(LONG))
            asked += [s["question_id"] for s in says(actions) if s["kind"] == "question"]
        return asked

    assert asyncio.run(run()) == ["q_1", "q_2", "q_3"]


async def test_follow_up_only_from_the_approved_list_and_at_most_two() -> None:
    selector = ScriptedSelector("p_1a", "p_1b", "p_1c")
    engine = Engine(make_config(), selector)
    engine.start()
    first = await engine.handle(answer("short answer"))
    probe = says(first)[0]
    assert probe["kind"] == "probe"
    assert probe["probe_id"] == "p_1a"
    second = await engine.handle(answer("a bit more"))
    assert says(second)[0]["probe_id"] == "p_1b"
    third = await engine.handle(answer("and more"))  # two used: moves on, the selector is not asked
    assert says(third)[0]["kind"] == "question"
    assert says(third)[0]["question_id"] == "q_2"
    assert len(selector.calls) == 2
    assert [s["probe_id"] for s in stored(first) + stored(second) if s.get("probe_id")] == [
        "p_1a",
        "p_1b",
    ]


async def test_a_probe_outside_the_list_is_never_asked() -> None:
    engine = Engine(make_config(), ScriptedSelector("p_made_up"))
    engine.start()
    actions = await engine.handle(answer("short"))
    assert says(actions)[0]["kind"] == "question"
    assert says(actions)[0]["question_id"] == "q_2"


async def test_are_you_a_human_gets_a_true_answer_and_the_question_returns(engine: Engine) -> None:
    engine.start()
    for text in ("Are you a human?", "wait, am I talking to a real person?"):
        actions = await engine.handle(answer(text))
        out = says(actions)
        assert out[0]["notice"] == "not_human"
        assert "I am not a human" in out[0]["text"]
        assert "AI" in out[0]["text"]
        assert out[1]["kind"] == "question"
        assert out[1]["question_id"] == "q_1"
    persian = await engine.handle(answer("شما آدم هستی؟"))
    assert "نه، من انسان نیستم" in says(persian)[0]["text"]


async def test_repeat_is_free_and_does_not_count_as_an_answer(engine: Engine) -> None:
    engine.start()
    actions = await engine.handle(answer("Can you repeat the question please?"))
    assert says(actions)[0]["kind"] == "question"
    assert says(actions)[0]["again"] is True
    assert "answer" not in [s["kind"] for s in stored(actions)]
    assert engine.state.answers == []
    assert engine.state.index == 0


async def test_nothing_is_promised_and_pay_questions_go_to_the_recruiter(engine: Engine) -> None:
    engine.start()
    pay = await engine.handle(answer("What is the salary for this role?"))
    assert "recruiter" in says(pay)[0]["text"]
    assert says(pay)[0]["question_id"] == "q_1"
    outcome = await engine.handle(answer("Will I get the job?"))
    assert "cannot say anything about the result" in says(outcome)[0]["text"]
    assert engine.state.index == 0


async def test_company_question_is_answered_from_the_about_text_only() -> None:
    engine = Engine(
        make_config(about_text="We are an online shop with 40 people in Tehran."),
        ScriptedSelector(),
    )
    engine.start()
    actions = await engine.handle(answer("Can you tell me about the company?"))
    assert "online shop with 40 people" in says(actions)[0]["text"]
    engine2 = Engine(make_config(), ScriptedSelector())
    engine2.start()
    unknown = await engine2.handle(answer("Can you tell me about the company?"))
    assert "recruiter" in says(unknown)[0]["text"]


async def test_off_topic_is_brought_back_politely_without_judgement(engine: Engine) -> None:
    engine.start()
    actions = await engine.handle(answer("you are so stupid"))
    assert "get back to the question" in says(actions)[0]["text"]
    assert engine.state.index == 0


async def test_silence_offers_to_move_on_once_then_a_yes_moves_on(engine: Engine) -> None:
    engine.start(ts=0)
    assert await engine.handle(Inbound("tick", ts=10_000)) == []
    offer = await engine.handle(Inbound("tick", ts=26_000))
    assert says(offer)[0]["notice"] == "silence"
    again = await engine.handle(Inbound("tick", ts=60_000))
    assert again == []  # only once
    moved = await engine.handle(answer("yes"))
    assert any(s["kind"] == "question" and s["question_id"] == "q_2" for s in says(moved))
    assert any(s.get("flags") == ["skipped"] for s in stored(moved))


async def test_time_warning_30_seconds_before_the_limit_and_never_a_cut_off() -> None:
    engine = Engine(
        make_config(questions=(make_question(1, limit=60), make_question(2))), ScriptedSelector()
    )
    engine.start(ts=0)
    engine.state.answers.append("talking")
    assert await engine.handle(Inbound("tick", ts=20_000)) == []
    warn = await engine.handle(Inbound("tick", ts=31_000))
    assert says(warn)[0]["notice"] == "time_warning"
    assert (
        await engine.handle(Inbound("tick", ts=300_000)) == []
    )  # warned once, nothing forces an end
    assert engine.state.index == 0


async def test_extra_time_multiplies_the_limit() -> None:
    engine = Engine(
        make_config(
            questions=(make_question(1, limit=60), make_question(2)),
            accommodations=frozenset({"extra_time"}),
        ),
        ScriptedSelector(),
    )
    start = engine.start(ts=0)
    assert says(start)[1]["limit_sec"] == 90
    engine.state.answers.append("talking")
    assert await engine.handle(Inbound("tick", ts=40_000)) == []
    assert says(await engine.handle(Inbound("tick", ts=61_000)))[0]["notice"] == "time_warning"


async def test_breaks_wait_for_continue_between_questions() -> None:
    engine = Engine(make_config(accommodations=frozenset({"breaks"})), ScriptedSelector())
    engine.start()
    pause = await engine.handle(answer(LONG))
    assert says(pause)[0]["kind"] == "break"
    assert engine.state.index == 1
    assert engine.state.awaiting_continue
    ask = await engine.handle(Inbound("continue", ts=5000))
    assert says(ask)[0]["question_id"] == "q_2"


async def test_finishing_every_question_completes_fully() -> None:
    engine = Engine(make_config(questions=(make_question(1), make_question(2))), ScriptedSelector())
    engine.start()
    await engine.handle(answer(LONG))
    last = await engine.handle(answer(LONG))
    assert says(last)[0]["kind"] == "closing"
    assert "no decision is made automatically" in says(last)[0]["text"]
    assert [a.data["completion"] for a in last if a.type == "complete"] == ["full"]
    assert engine.done
    assert await engine.handle(answer("more")) == []


async def test_ending_early_is_partial() -> None:
    engine = Engine(make_config(), ScriptedSelector())
    engine.start()
    await engine.handle(answer(LONG))
    end = await engine.handle(Inbound("end", ts=9000))
    assert [a.data["completion"] for a in end if a.type == "complete"] == ["partial"]


async def test_resume_continues_from_the_same_question_with_probes_kept() -> None:
    engine = Engine(make_config(), ScriptedSelector("p_1a"))
    engine.start()
    await engine.handle(answer("short"))
    saved = State.load(engine.state.dump())  # what the bus keeps for two hours
    again = Engine(make_config(), ScriptedSelector("p_1b"), saved)
    resumed = again.resume(ts=70_000)
    assert says(resumed)[0]["question_id"] == "q_1"
    assert "We are back" in says(resumed)[0]["text"]
    follow = await again.handle(answer("more"))
    assert says(follow)[0]["probe_id"] == "p_1b"  # p_1a is not asked twice


def test_state_is_rebuilt_from_the_stored_transcript() -> None:
    config = make_config()
    messages: list[dict[str, Any]] = [
        {"speaker": "ai", "kind": "question", "question_id": "q_1", "probe_id": None, "text": "?"},
        {
            "speaker": "candidate",
            "kind": "answer",
            "question_id": "q_1",
            "probe_id": None,
            "text": "a1",
        },
        {"speaker": "ai", "kind": "question", "question_id": "q_2", "probe_id": None, "text": "?"},
        {
            "speaker": "candidate",
            "kind": "answer",
            "question_id": "q_2",
            "probe_id": None,
            "text": "a2",
        },
        {"speaker": "ai", "kind": "probe", "question_id": "q_2", "probe_id": "p_2a", "text": "?"},
    ]
    state = state_from_messages(config, 1, messages)
    assert state.index == 1
    assert state.probes_used == ["p_2a"]
    assert state.answers == ["a2"]
    assert state.answered_questions == ["q_1", "q_2"]


async def test_empty_turn_is_not_an_answer(engine: Engine) -> None:
    engine.start()
    actions = await engine.handle(Inbound("answer", text="  ", ts=1))
    assert says(actions)[0]["notice"] == "empty"
    assert engine.state.answers == []


def test_config_from_api_picks_the_language_and_disclosure() -> None:
    payload = {
        "session": {
            "language": "fa",
            "type": "practice",
            "accommodations": ["slow_tts"],
            "company": "",
            "about_text": "",
        },
        "kit": {
            "questions": [
                {
                    "id": "q1",
                    "competency_id": "c1",
                    "text_fa": "سؤال",
                    "text_en": "Q",
                    "probes": [{"id": "p1", "text_fa": "پ"}],
                }
            ],
            "rubric": [{"id": "c1", "name_fa": "شایستگی", "name_en": "Comp"}],
            "audio_keys": {"q1": "tenant/audio/q1.ogg"},
        },
        "disclosure": {"fa": disclosure.compose("fa"), "en": disclosure.compose("en")},
    }
    config = config_from_api(payload)
    assert config.language == "fa"
    assert config.slow
    assert config.questions[0].competency == "شایستگی"
    engine = Engine(config, ScriptedSelector())
    out = says(engine.start())
    assert "مصاحبه‌گر هوش مصنوعی" in out[0]["text"]
    assert out[1]["audio"] == "tenant/audio/q1.ogg"
    assert out[1]["slow"] is True


@pytest.mark.parametrize("text", ["دوباره بگو لطفاً", "یه بار دیگه بپرس", "I didn't catch that"])
async def test_repeat_requests_in_both_languages(text: str, engine: Engine) -> None:
    engine.start()
    actions = await engine.handle(answer(text))
    assert says(actions)[0]["again"] is True
