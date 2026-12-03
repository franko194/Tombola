from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ORMModel(BaseModel):
    model_config = {"from_attributes": True}


class SessionCreate(BaseModel):
    name: str
    date: str


class SessionUpdate(BaseModel):
    name: str | None = None
    date: str | None = None
    status: str | None = None


class SessionDuplicate(BaseModel):
    name: str
    date: str


class SessionOut(ORMModel):
    id: int
    name: str
    date: str
    status: str
    created_at: str
    updated_at: str


class ParticipantCreate(BaseModel):
    name: str
    ai_level: int = Field(ge=0, le=5)


class ParticipantUpdate(BaseModel):
    name: str | None = None
    ai_level: int | None = Field(default=None, ge=0, le=5)


class ParticipantOut(ORMModel):
    id: int
    session_id: int
    name: str
    ai_level: int


class UseCaseCreate(BaseModel):
    title: str
    description: str | None = None


class UseCaseUpdate(BaseModel):
    title: str | None = None
    description: str | None = None


class UseCaseOut(ORMModel):
    id: int
    session_id: int
    title: str
    description: str | None = None


class TeamGenerateRequest(BaseModel):
    number_of_teams: int = Field(ge=1)


class ManualTeamIn(BaseModel):
    team_id: int
    participant_ids: list[int]


class ManualTeamsUpdate(BaseModel):
    teams: list[ManualTeamIn] = Field(min_length=1)


class TeamMemberOut(BaseModel):
    id: int
    name: str
    ai_level: int


class TeamOut(BaseModel):
    id: int
    name: str
    average_ai_level: float
    total_ai_score: int
    members: list[TeamMemberOut]


class BalanceOut(BaseModel):
    highest_average: float
    lowest_average: float
    average_gap: float


class TeamsResponse(BaseModel):
    teams: list[TeamOut]
    balance: BalanceOut


class TeamInsightsOut(BaseModel):
    summary: str
    strengths: list[str]
    recommendations: list[str]
    generated_by: str


class AssignmentRequest(BaseModel):
    mode: str = "random"


class AssignmentOut(BaseModel):
    id: int
    team_id: int
    use_case_id: int
    assigned_at: str
    team_name: str
    use_case_title: str
    use_case_description: str | None = None


class ResultsOut(BaseModel):
    session: SessionOut
    teams: list[TeamOut]
    assignments: list[AssignmentOut]


class JudgeIdentifyRequest(BaseModel):
    name: str
    email: str | None = None
    organization: str | None = None
    # The judge confirmed that a name already registered in this session is theirs (for example, a new phone).
    confirm_existing: bool = False


class RegistrationUpdate(BaseModel):
    open: bool


class JudgeOut(ORMModel):
    id: int
    name: str
    email: str
    organization: str | None = None
    active: bool


class JudgeIdentifyOut(BaseModel):
    judge: JudgeOut
    vote_token: str


class SessionJudgeOut(BaseModel):
    judge: JudgeOut
    status: str
    checked_in_at: str | None = None
    voted_teams: int = 0


class EvaluationCriterionOut(ORMModel):
    id: int
    session_id: int
    name: str
    weight: float
    max_score: int
    order: int
    active: bool


class ScoreItemIn(BaseModel):
    criterion_id: int
    score: int = Field(ge=1, le=5)


class TeamScoreSubmit(BaseModel):
    judge_id: int
    team_id: int
    scores: list[ScoreItemIn]
    comment: str | None = None


class JudgeScoreOut(BaseModel):
    team_id: int
    criterion_id: int
    score: int
    comment: str | None = None


class TeamRankingOut(BaseModel):
    team_id: int
    team_name: str
    average_score: float
    votes_count: int
    judges_count: int


class TeamJudgeFeedbackOut(BaseModel):
    team_id: int
    team_name: str
    summary: str
    strengths: list[str]
    opportunities: list[str]
    final_recommendation: str
    average_score: float
    judge_comments: list[str]


class EvaluationReportOut(BaseModel):
    session: SessionOut
    generated_by: str
    executive_summary: str
    learnings: list[str]
    recommendations: list[str]
    ranking: list[TeamRankingOut]
    team_feedback: list[TeamJudgeFeedbackOut]
    markdown: str


class EvaluationOut(BaseModel):
    id: int
    session: SessionOut
    token: str
    status: str
    registration_open: bool
    judge_url: str
    criteria: list[EvaluationCriterionOut]
    judges: list[SessionJudgeOut]
    ranking: list[TeamRankingOut]


class PublicEvaluationOut(BaseModel):
    session: SessionOut
    token: str
    status: str
    registration_open: bool
    criteria: list[EvaluationCriterionOut]
    teams: list[TeamOut]
    assignments: list[AssignmentOut]


class DrawHistoryOut(BaseModel):
    id: int
    session_id: int
    session_name: str
    reason: str
    note: str | None = None
    created_at: str
    teams: list[dict]
    assignments: list[dict]


class DrawHistoryUpdate(BaseModel):
    note: str | None = None


TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
EventType = Literal["friday", "workshop", "hackathon", "visit", "other"]


class ClientVisitCreate(BaseModel):
    company_name: str = Field(min_length=1)
    contact: str | None = None
    notes: str | None = None
    visit_date: date
    is_internal: bool = False
    tentative: bool = False
    event_type: EventType = "other"
    start_time: str = Field(default="09:00", pattern=TIME_PATTERN)
    end_time: str = Field(default="18:00", pattern=TIME_PATTERN)


class ClientVisitUpdate(BaseModel):
    company_name: str | None = Field(default=None, min_length=1)
    contact: str | None = None
    notes: str | None = None
    visit_date: date | None = None
    is_internal: bool | None = None
    tentative: bool | None = None
    event_type: EventType | None = None
    start_time: str | None = Field(default=None, pattern=TIME_PATTERN)
    end_time: str | None = Field(default=None, pattern=TIME_PATTERN)


class ClientVisitOut(ORMModel):
    id: int
    company_name: str
    contact: str | None = None
    notes: str | None = None
    visit_date: date
    is_internal: bool
    tentative: bool
    event_type: str
    start_time: str
    end_time: str


class CalendarSummaryRequest(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class CalendarSummaryOut(BaseModel):
    summary: str
