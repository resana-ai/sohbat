"""The interview as a state machine: pure, transport-free, testable without a clock or a network.

``Engine.handle`` takes what the candidate did (an :class:`Inbound`) and returns what to do
(:class:`Action` objects: say this, store that, move the pointer, finish). It always asks the
kit's questions in the kit's order, follows up only from the approved probes (at most two per
question), answers "are you a human?" truthfully, repeats a question without penalty, offers once to
move on after a long silence, warns gently 30 seconds before a question's time and never cuts the
candidate off, and promises nothing. A resume continues from the same question (spec §3, §10).
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sohbat_common import disclosure
from sohbat_common.heuristics import word_count
from sohbat_conductor.intents import Intent, classify
from sohbat_conductor.probes import Choice, Probe, RuleSelector, Selector
from sohbat_conductor.words import t

MAX_PROBES = 2
SILENCE_SECONDS = 25
WARN_BEFORE_SECONDS = 30


class Kind(StrEnum):
    DISCLOSURE = "disclosure"
    QUESTION = "question"
    PROBE = "probe"
    NOTICE = "notice"
    BREAK = "break"
    CLOSING = "closing"


@dataclass(frozen=True, slots=True)
class QuestionSpec:
    id: str
    competency: str
    text_fa: str
    text_en: str
    time_limit_sec: int
    max_probes: int
    probes: tuple[Probe, ...]

    def text(self, language: str) -> str:
        return (self.text_en or self.text_fa) if language == "en" else self.text_fa


@dataclass(frozen=True, slots=True)
class Config:
    language: str
    questions: tuple[QuestionSpec, ...]
    disclosure_text: str
    session_type: str = "ai_interview"
    accommodations: frozenset[str] = frozenset()
    company: str = ""
    about_text: str = ""
    audio_keys: dict[str, str] = field(default_factory=dict)

    @property
    def extra_time(self) -> bool:
        return "extra_time" in self.accommodations

    @property
    def breaks(self) -> bool:
        return "breaks" in self.accommodations

    @property
    def slow(self) -> bool:
        return "slow_tts" in self.accommodations


@dataclass(slots=True)
class Inbound:
    """What the room sent: ``answer`` (a finished turn), ``repeat``, ``skip``, ``hello`` (the room
    is (back) here), ``continue`` (after a break), ``end``, or a ``tick`` of the clock."""

    t: str
    text: str = ""
    source: str = "text"
    confidence: float | None = None
    duration_ms: int | None = None
    ts: int = 0  # ms since the session started (the worker fills it in)


@dataclass(slots=True)
class Action:
    """``say``: show and speak; ``store``: write transcript pieces; ``index``: the pointer moved;
    ``complete``: the session is over."""

    type: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class State:
    phase: str = "new"  # new | asking | closing | done
    index: int = 0
    probes_used: list[str] = field(default_factory=list)  # ids used on the current question
    answers: list[str] = field(
        default_factory=list
    )  # the candidate's turns on the current question
    question_started_ms: int = 0
    warned: bool = False
    silence_offered: bool = False
    awaiting_skip: bool = False
    awaiting_continue: bool = False
    answered_questions: list[str] = field(default_factory=list)
    started: bool = False

    def dump(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__slots__}

    @classmethod
    def load(cls, data: dict[str, Any]) -> State:
        state = cls()
        for key, value in data.items():
            if key in cls.__slots__:
                setattr(state, key, value)
        return state


class Engine:
    def __init__(
        self, config: Config, selector: Selector | None = None, state: State | None = None
    ) -> None:
        self.cfg = config
        self.selector = selector or RuleSelector()
        self.state = state or State()

    # --- helpers --------------------------------------------------------------------------
    @property
    def question(self) -> QuestionSpec:
        return self.cfg.questions[self.state.index]

    @property
    def done(self) -> bool:
        return self.state.phase == "done"

    def _say(
        self,
        kind: Kind,
        text: str,
        *,
        question: QuestionSpec | None = None,
        probe: Probe | None = None,
        **extra: Any,
    ) -> Action:
        data: dict[str, Any] = {"kind": kind.value, "text": text, "slow": self.cfg.slow}
        if question is not None:
            data.update(
                question_id=question.id,
                index=self.cfg.questions.index(question) + 1,
                total=len(self.cfg.questions),
                limit_sec=self._limit(question),
            )
            if audio := self.cfg.audio_keys.get(question.id):
                data["audio"] = audio
        if probe is not None:
            data["probe_id"] = probe.id
        data.update(extra)
        return Action("say", data)

    def _limit(self, question: QuestionSpec) -> int:
        return int(question.time_limit_sec * (1.5 if self.cfg.extra_time else 1.0))

    def _store(self, speaker: str, kind: str, text: str, ts: int, **extra: Any) -> Action:
        return Action(
            "store",
            {"speaker": speaker, "kind": kind, "text": text, "start_ms": ts, "end_ms": ts, **extra},
        )

    def _ask(self, ts: int, *, first: bool = False, prefix: str = "") -> list[Action]:
        q = self.question
        lang = self.cfg.language
        self.state.question_started_ms = ts
        self.state.warned = self.state.silence_offered = self.state.awaiting_skip = False
        label = t(lang, "first" if first and self.state.index == 0 else "next_question")
        text = f"{prefix}{label} {q.text(lang)}".strip()
        return [
            self._say(Kind.QUESTION, text, question=q, spoken=f"{label} {q.text(lang)}"),
            self._store("ai", "question", q.text(lang), ts, question_id=q.id),
            Action("index", {"question_index": self.state.index}),
        ]

    def _reask(self, lead_key: str, ts: int) -> list[Action]:
        q = self.question
        lang = self.cfg.language
        return [
            self._say(Kind.QUESTION, f"{t(lang, lead_key)} {q.text(lang)}", question=q, again=True)
        ]

    # --- lifecycle ------------------------------------------------------------------------
    def start(self, ts: int = 0) -> list[Action]:
        """Begin: the spoken and written AI disclosure, then the first question."""
        if not self.cfg.questions:
            self.state.phase = "done"
            return [Action("complete", {"completion": "partial", "reason": "no_questions"})]
        lang = self.cfg.language
        self.state.phase, self.state.started = "asking", True
        actions = [
            self._say(
                Kind.DISCLOSURE,
                disclosure.compose(lang)
                if not self.cfg.disclosure_text
                else self.cfg.disclosure_text,
                badge=disclosure.SHORT_BADGE[lang],
            ),
            self._store("ai", "system", self.cfg.disclosure_text or disclosure.compose(lang), ts),
        ]
        return [*actions, *self._ask(ts, first=True)]

    def resume(self, ts: int = 0) -> list[Action]:
        """The room is back: continue from the same question, keeping what was already answered."""
        if self.done:
            return []
        if self.state.phase == "new":
            return self.start(ts)
        if self.state.phase == "closing":
            return self._finish(ts)
        q = self.question
        lang = self.cfg.language
        self.state.question_started_ms = ts
        return [
            self._say(Kind.QUESTION, f"{t(lang, 'resumed')} {q.text(lang)}", question=q, again=True)
        ]

    async def handle(self, event: Inbound) -> list[Action]:
        if self.done:
            return []
        ts = event.ts
        match event.t:
            case "hello":
                if self.state.awaiting_continue:
                    return self._after_break(ts)
                return self.resume(ts)
            case "continue":
                return self._after_break(ts)
            case "repeat":
                return self._reask("repeat", ts)
            case "skip":
                return self._skip(ts)
            case "end":
                return self._end(ts)
            case "tick":
                return self._tick(ts)
            case "answer" | "done":
                return await self._answer(event)
        return []

    # --- turns ----------------------------------------------------------------------------
    async def _answer(self, event: Inbound) -> list[Action]:
        lang, ts = self.cfg.language, event.ts
        text = event.text.strip()
        if self.state.phase != "asking":
            return []
        if not text:
            return [self._say(Kind.NOTICE, t(lang, "empty"), notice="empty")]
        verdict = classify(text, awaiting_skip=self.state.awaiting_skip)
        actions: list[Action] = []
        if verdict.intent is not Intent.ANSWER:
            handled = self._intent(verdict.intent, text, ts)
            if not verdict.also_answer or verdict.intent in {Intent.REPEAT, Intent.SKIP}:
                return handled
            actions.extend(handled[:-1] if handled and handled[-1].data.get("again") else handled)
        # an answer (or the answer part of a long turn that also asked about being an AI)
        self.state.awaiting_skip = False
        self.state.answers.append(text)
        flags = ["offtopic"] if verdict.intent is Intent.ABUSE else []
        actions.append(
            self._store(
                "candidate",
                "answer",
                text,
                ts,
                question_id=self.question.id,
                source=event.source,
                asr_confidence=event.confidence,
                end_ms=ts + int(event.duration_ms or 0),
                flags=flags,
            )
        )
        return [*actions, *await self._after_answer(ts)]

    def _intent(self, intent: Intent, text: str, ts: int) -> list[Action]:
        lang = self.cfg.language
        q = self.question
        notes = [self._store("candidate", "note", text, ts, question_id=q.id)]
        match intent:
            case Intent.HUMAN_CHECK:
                # answered in the language the person asked in (a Persian speaker in an English
                # interview still gets the truth in Persian)
                asked_in = "fa" if any("\u0600" <= ch <= "\u06ff" for ch in text) else "en"
                reply = disclosure.HUMAN_QUESTION_ANSWER[asked_in]
                return [
                    *notes,
                    self._say(
                        Kind.NOTICE, reply, notice="not_human", badge=disclosure.SHORT_BADGE[lang]
                    ),
                    self._store("ai", "system", reply, ts),
                    *self._reask("back_to_question", ts),
                ]
            case Intent.REPEAT:
                return self._reask("repeat", ts)
            case Intent.SKIP:
                return self._skip(ts, note=text)
            case Intent.COMPANY:
                about = self.cfg.about_text.strip()
                if about:
                    reply = f"{t(lang, 'company_prefix')}{about[:400]}"
                    return [
                        *notes,
                        self._say(Kind.NOTICE, reply, notice="company"),
                        *self._reask("back_to_question", ts),
                    ]
                return [*notes, *self._reask("company_unknown", ts)]
            case Intent.PAY_OR_LEGAL:
                return [*notes, *self._reask("pay_legal", ts)]
            case Intent.OUTCOME:
                return [*notes, *self._reask("outcome", ts)]
            case Intent.ABUSE:
                return [*notes, *self._reask("abuse", ts)]
        return []

    async def _after_answer(self, ts: int) -> list[Action]:
        q = self.question
        used = self.state.probes_used
        limit = min(q.max_probes, MAX_PROBES)
        if len(used) < limit and q.probes:
            choice: Choice = await self.selector.choose(
                question=q.text(self.cfg.language),
                competency=q.competency,
                answer=" ".join(self.state.answers),
                probes=list(q.probes),
                used=list(used),
                language=self.cfg.language,
            )
            if (
                choice.action == "probe"
                and choice.probe is not None
                and choice.probe.id not in used
            ):
                used.append(choice.probe.id)
                self.state.warned = False
                self.state.silence_offered = False
                return [
                    self._say(
                        Kind.PROBE,
                        choice.probe.text(self.cfg.language),
                        question=q,
                        probe=choice.probe,
                        chosen_by=choice.by,
                    ),
                    self._store(
                        "ai",
                        "probe",
                        choice.probe.text(self.cfg.language),
                        ts,
                        question_id=q.id,
                        probe_id=choice.probe.id,
                        flags=[f"selector:{choice.by}"],
                    ),
                ]
        return self._advance(ts)

    def _skip(self, ts: int, note: str | None = None) -> list[Action]:
        lang = self.cfg.language
        out: list[Action] = []
        if note:
            out.append(self._store("candidate", "note", note, ts, question_id=self.question.id))
        if not self.state.answers:
            out.append(
                self._store(
                    "candidate",
                    "system",
                    "[skipped]",
                    ts,
                    question_id=self.question.id,
                    flags=["skipped"],
                )
            )
        out.append(self._say(Kind.NOTICE, t(lang, "skip_ok"), notice="skip"))
        return [*out, *self._advance(ts)]

    def _advance(self, ts: int) -> list[Action]:
        q = self.question
        if self.state.answers:
            self.state.answered_questions.append(q.id)
        self.state.probes_used, self.state.answers = [], []
        self.state.index += 1
        if self.state.index >= len(self.cfg.questions):
            self.state.index = len(self.cfg.questions) - 1
            return self._finish(ts)
        if self.cfg.breaks:
            self.state.awaiting_continue = True
            return [
                self._say(Kind.BREAK, t(self.cfg.language, "break"), notice="break"),
                Action("index", {"question_index": self.state.index}),
            ]
        return self._ask(ts)

    def _after_break(self, ts: int) -> list[Action]:
        if not self.state.awaiting_continue:
            return self.resume(ts)
        self.state.awaiting_continue = False
        return self._ask(ts)

    def _finish(self, ts: int) -> list[Action]:
        lang = self.cfg.language
        self.state.phase = "done"
        key = "closing_practice" if self.cfg.session_type == "practice" else "closing"
        full = len({*self.state.answered_questions}) >= len(self.cfg.questions)
        return [
            self._say(Kind.CLOSING, t(lang, key)),
            self._store("ai", "system", t(lang, key), ts),
            Action("complete", {"completion": "full" if full else "partial"}),
        ]

    def _end(self, ts: int) -> list[Action]:
        if self.state.answers:
            self.state.answered_questions.append(self.question.id)
            self.state.answers = []
        lang = self.cfg.language
        self.state.phase = "done"
        full = len({*self.state.answered_questions}) >= len(self.cfg.questions)
        return [
            self._say(Kind.CLOSING, t(lang, "stopped")),
            Action("complete", {"completion": "full" if full else "partial"}),
        ]

    def _tick(self, ts: int) -> list[Action]:
        """Gentle timing: a heads-up 30 seconds before the question's time, one offer to move on
        after a long silence. Nothing ever cuts the candidate off."""
        if self.state.phase != "asking" or self.state.awaiting_continue:
            return []
        lang = self.cfg.language
        elapsed = (ts - self.state.question_started_ms) / 1000
        out: list[Action] = []
        if (
            self.state.answers
            and not self.state.warned
            and elapsed >= self._limit(self.question) - WARN_BEFORE_SECONDS
        ):
            self.state.warned = True
            out.append(self._say(Kind.NOTICE, t(lang, "time_warning"), notice="time_warning"))
        if (
            not self.state.answers
            and not self.state.silence_offered
            and elapsed >= SILENCE_SECONDS * (1.5 if self.cfg.extra_time else 1)
        ):
            self.state.silence_offered = True
            self.state.awaiting_skip = True
            out.append(self._say(Kind.NOTICE, t(lang, "silence"), notice="silence"))
        return out


def config_from_api(payload: dict[str, Any]) -> Config:
    """Build the engine's config from the API's ``/internal/v1/sessions/{id}/config`` answer."""
    session = payload["session"]
    kit = payload["kit"]
    language = "en" if session["language"] == "en" else "fa"
    names = {
        c["id"]: (c.get("name_en") if language == "en" and c.get("name_en") else c["name_fa"])
        for c in kit["rubric"]
    }
    questions = tuple(
        QuestionSpec(
            id=q["id"],
            competency=names.get(q["competency_id"], ""),
            text_fa=q["text_fa"],
            text_en=q.get("text_en", ""),
            time_limit_sec=int(q.get("time_limit_sec", 120)),
            max_probes=int(q.get("max_probes", 2)),
            probes=tuple(
                Probe(p["id"], p.get("text_fa", ""), p.get("text_en", ""))
                for p in q.get("probes", [])
            ),
        )
        for q in kit["questions"]
    )
    return Config(
        language=language,
        questions=questions,
        disclosure_text=payload["disclosure"][language],
        session_type=session["type"],
        accommodations=frozenset(session.get("accommodations", [])),
        company=session.get("company", ""),
        about_text=session.get("about_text", ""),
        audio_keys={k: v for k, v in (kit.get("audio_keys") or {}).items() if isinstance(v, str)},
    )


def state_from_messages(
    config: Config, question_index: int, messages: list[dict[str, Any]]
) -> State:
    """Rebuild where an interview stands from the stored transcript (the database is the truth;
    the bus state is a cache): the pointer, probes already used, answers on the current question."""
    state = State(
        phase="asking" if messages else "new",
        index=min(question_index, max(len(config.questions) - 1, 0)),
        started=bool(messages),
    )
    if not config.questions:
        return state
    current = config.questions[state.index].id
    answered: list[str] = []
    for m in messages:
        if m["speaker"] == "candidate" and m["kind"] == "answer" and m["question_id"]:
            if m["question_id"] not in answered:
                answered.append(m["question_id"])
            if m["question_id"] == current:
                state.answers.append(m["text"])
        if m["kind"] == "probe" and m.get("probe_id") and m["question_id"] == current:
            state.probes_used.append(m["probe_id"])
    state.answered_questions = [q for q in answered if q != current or state.answers]
    return state


_ = word_count
