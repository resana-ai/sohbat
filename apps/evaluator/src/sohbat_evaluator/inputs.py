"""What the evaluator is allowed to see: text, and only text (spec §10.5).

The evaluator receives the words of the candidate's answers, the kit's questions and the rubric,
nothing else: no audio, no video, no image, no tone, no emotion, no speaking rate, no accent.
Every model here has ``extra="forbid"``, so a field that would carry such a signal cannot even be
constructed; a test in CI feeds each such field and expects a refusal.
"""

from pydantic import BaseModel, ConfigDict, Field


class Line(BaseModel):
    """One piece of what the candidate said, as text, with where it sits in the session."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(max_length=40)
    question_id: str | None = Field(default=None, max_length=40)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=8000)


class Anchors(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    level1: str
    level2: str
    level3: str
    level4: str


class CompetencyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    anchors: Anchors


class QuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    text: str


class ScoreInput(BaseModel):
    """The whole input of one competency's scoring: the rubric, the questions and the answers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    competency: CompetencyIn
    questions: list[QuestionIn]
    lines: list[Line]

    @property
    def text(self) -> str:
        return " ".join(line.text for line in self.lines)
