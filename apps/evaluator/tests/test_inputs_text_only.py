"""The evaluator sees text and nothing else (spec §10.5): every signal about a face, a voice, an
accent, an emotion or a person is refused when it is fed to the input schema."""

from typing import Any

import pytest
from pydantic import ValidationError

from sohbat_evaluator.inputs import Anchors, CompetencyIn, Line, QuestionIn, ScoreInput

ANCHORS = Anchors(level1="a", level2="b", level3="c", level4="d")
FORBIDDEN = [
    "audio",
    "audio_url",
    "video",
    "image",
    "face",
    "gaze",
    "emotion",
    "sentiment",
    "tone",
    "pitch",
    "speaking_rate",
    "words_per_minute",
    "accent",
    "dialect",
    "gender",
    "age",
    "name",
    "phone",
    "resume",
    "photo",
]


def line(**extra: object) -> Line:
    base: dict[str, Any] = {"id": "l1", "start_ms": 0, "end_ms": 1000, "text": "hello there"}
    return Line(**{**base, **extra})  # type: ignore[arg-type]


@pytest.mark.parametrize("field", FORBIDDEN)
def test_a_line_refuses_any_non_text_signal(field: str) -> None:
    with pytest.raises(ValidationError):
        line(**{field: "x"})


@pytest.mark.parametrize("field", FORBIDDEN)
def test_the_score_input_refuses_any_non_text_signal(field: str) -> None:
    payload = {
        "competency": CompetencyIn(id="c1", name="Problem solving", anchors=ANCHORS),
        "questions": [QuestionIn(id="q1", text="Tell me")],
        "lines": [line()],
        field: "x",
    }
    with pytest.raises(ValidationError):
        ScoreInput(**payload)  # type: ignore[arg-type]


def test_text_only_input_is_accepted() -> None:
    inp = ScoreInput(
        competency=CompetencyIn(id="c1", name="Problem solving", anchors=ANCHORS),
        questions=[QuestionIn(id="q1", text="Tell me")],
        lines=[line(), line(id="l2", text="second part")],
    )
    assert inp.text == "hello there second part"


def test_lines_are_frozen() -> None:
    with pytest.raises(ValidationError):
        line().text = "changed"  # type: ignore[misc]
