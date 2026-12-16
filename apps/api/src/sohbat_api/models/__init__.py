"""Every table of the product, imported so Alembic and the tests see the full metadata."""

from sohbat_api.models.interviews import (
    AlternativeRequest,
    HumanReviewRequest,
    Interview,
    Invitation,
    PublicLink,
)
from sohbat_api.models.kits import (
    Competency,
    Kit,
    KitVersion,
    PracticeTemplate,
    Question,
    QuestionBankItem,
)
from sohbat_api.models.live import LiveParticipant, LiveSession, ScorecardDraft
from sohbat_api.models.org import (
    EvalRun,
    EvaluationJob,
    FairnessSnapshot,
    OrgSettings,
    UsageLedger,
)
from sohbat_api.models.platform import OutboxEvent, ProcessedEvent, RateCounter
from sohbat_api.models.practice import (
    PracticeFeedback,
    PracticePlan,
    PracticeRating,
    UserSettings,
)
from sohbat_api.models.reports import CompetencyScore, Evidence, Report, Review
from sohbat_api.models.sessions import (
    Accommodation,
    AsyncUpload,
    Consent,
    Recording,
    Session,
    TranscriptCorrection,
    TranscriptSegment,
)

__all__ = [
    "Accommodation",
    "AlternativeRequest",
    "AsyncUpload",
    "Competency",
    "CompetencyScore",
    "Consent",
    "EvalRun",
    "EvaluationJob",
    "Evidence",
    "FairnessSnapshot",
    "HumanReviewRequest",
    "Interview",
    "Invitation",
    "Kit",
    "KitVersion",
    "LiveParticipant",
    "LiveSession",
    "OrgSettings",
    "OutboxEvent",
    "PracticeFeedback",
    "PracticePlan",
    "PracticeRating",
    "PracticeTemplate",
    "ProcessedEvent",
    "PublicLink",
    "Question",
    "QuestionBankItem",
    "RateCounter",
    "Recording",
    "Report",
    "Review",
    "ScorecardDraft",
    "Session",
    "TranscriptCorrection",
    "TranscriptSegment",
    "UsageLedger",
    "UserSettings",
]
