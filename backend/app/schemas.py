from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

Language = str
LearnerLevel = Literal["beginner", "intermediate", "advanced"]
TutorType = Literal["explain", "error", "debug", "chat", "exercise"]
ProviderType = Literal["ollama", "openai", "gemini", "anthropic"]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    learner_level: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    learner_level: LearnerLevel | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    role: Literal["student", "admin"] | None = None


class SessionCreate(BaseModel):
    title: str = Field(default="Untitled session", max_length=200)
    language: Language = "python"
    source_code: str = ""


class SessionUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    language: Language | None = None


class SessionOut(BaseModel):
    id: int
    title: str
    language: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SnapshotOut(BaseModel):
    id: int
    session_id: int
    source_code: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SnapshotCreate(BaseModel):
    source_code: str


class ChatMessageOut(BaseModel):
    id: int
    role: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionDetail(SessionOut):
    latest_code: str = ""
    chat_messages: list[ChatMessageOut] = []
    recent_requests: list["TutorRequestOut"] = []


class TutorBaseIn(BaseModel):
    session_id: int
    source_code: str = Field(max_length=20000)
    language: Language
    learner_level: LearnerLevel = "beginner"
    agent_id: int | None = None
    provider_type: ProviderType | None = None
    online_base_url: str | None = Field(default=None, max_length=300)
    online_model: str | None = Field(default=None, max_length=120)
    online_api_key: str | None = Field(default=None, max_length=300)


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider_type: ProviderType = "openai"
    base_url: str = Field(min_length=8, max_length=300)
    model: str = Field(min_length=1, max_length=120)
    api_key: str = Field(default="", max_length=300)
    is_default: bool = False


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    provider_type: ProviderType | None = None
    base_url: str | None = Field(default=None, min_length=8, max_length=300)
    model: str | None = Field(default=None, min_length=1, max_length=120)
    api_key: str | None = Field(default=None, max_length=300)
    is_default: bool | None = None


class AgentOut(BaseModel):
    id: int
    name: str
    provider_type: str
    base_url: str
    model: str
    has_api_key: bool
    api_key_preview: str
    is_default: bool
    created_at: datetime


class AgentTestIn(BaseModel):
    agent_id: int | None = None
    provider_type: ProviderType = "openai"
    base_url: str = Field(default="https://ollama.com", max_length=300)
    model: str = Field(default="qwen3-coder:480b-cloud", max_length=120)
    api_key: str = Field(default="", max_length=300)


class ExplainIn(TutorBaseIn):
    pass


class ErrorExplainIn(TutorBaseIn):
    error_message: str = Field(min_length=1, max_length=4000)


class DebugIn(TutorBaseIn):
    hint_level: Literal[1, 2, 3] = 1
    error_message: str = ""


class ChatIn(TutorBaseIn):
    message: str = Field(min_length=1, max_length=4000)


class ExecuteIn(BaseModel):
    session_id: int
    source_code: str = Field(max_length=20000)
    language: Language
    stdin: str = Field(default="", max_length=4000)


class FeedbackIn(BaseModel):
    helpful: bool
    comment: str = Field(default="", max_length=2000)


class TutorRequestOut(BaseModel):
    id: int
    session_id: int
    type: str
    learner_level: str
    hint_level: int | None
    response: dict[str, Any]
    model_name: str
    latency_ms: int
    created_at: datetime
    disclaimer: str = (
        "AI output may be incorrect. Verify explanations and fixes against your own understanding."
    )


class AnalysisFinding(BaseModel):
    tool: str
    severity: str
    line: int | None = None
    message: str
    rule: str | None = None


class AnalysisResult(BaseModel):
    language: str
    syntax_ok: bool
    findings: list[AnalysisFinding] = []


class LineExplanation(BaseModel):
    line: int
    explanation: str


class ExplainOut(BaseModel):
    summary: str
    line_explanations: list[LineExplanation]
    concepts: list[str] = []
    notes: str = ""


class ErrorOut(BaseModel):
    meaning: str
    likely_cause: str
    line: int | None = None
    how_to_avoid: str
    concepts: list[str] = []


class DebugOut(BaseModel):
    hint_level: int
    hint: str
    problem_area: str = ""
    corrected_code: str | None = None
    before_after: str | None = None
    concepts: list[str] = []


class ChatOut(BaseModel):
    answer: str
    example: str | None = None
    concepts: list[str] = []


class ExerciseOutModel(BaseModel):
    title: str
    description: str
    starter_code: str
    solution: str
    concept: str


class ExerciseOut(BaseModel):
    id: int
    title: str
    description: str
    starter_code: str
    solution: str | None = None
    status: str
    concept_name: str
    created_at: datetime


class MistakeOut(BaseModel):
    id: int
    concept_name: str
    summary: str
    line_number: int | None
    resolved: bool
    created_at: datetime


class ConceptStat(BaseModel):
    concept: str
    total: int
    unresolved: int
    mastery: str


class DashboardOut(BaseModel):
    sessions_count: int
    requests_count: int
    unresolved_mistakes: int
    resolved_mistakes: int
    by_concept: list[ConceptStat]
    trend: list[dict[str, Any]]
    weak_concepts: list[str]


class SystemStatsOut(BaseModel):
    users: int
    sessions: int
    tutor_requests: int
    ai_failures: int
    avg_latency_ms: float
    helpful_rate: float | None


SessionDetail.model_rebuild()
