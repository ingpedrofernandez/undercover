"""The shapes of the backend's requests and responses."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message", "read", "error"]
RunKind = Literal["dispatch", "evaluation"]
EvalSet = Literal["evaluation", "held_out"]
RunStatus = Literal["running", "finished", "stopped"]
Effort = Literal["default", "none", "minimal", "low", "medium"]
DiffKind = Literal["added", "removed", "unchanged"]
GradeLetter = Literal["F", "C", "B", "A"]
RoundStage = Literal[
    "first_evaluations",
    "improving",
    "waiting_for_change",
    "evaluating",
    "verdict",
    "waiting_for_recipe",
    "finished",
    "stopped",
]
ProposalKind = Literal["change", "recipe"]
ProposalStatus = Literal["waiting", "approved", "rejected", "withdrawn"]
VerdictKind = Literal["kept", "rolled_back"]
DecisionOnProposal = Literal["approve", "reject"]
VersionStatus = Literal["kept", "testing", "rolled_back", "stopped"]
Agents = Annotated[
    int, Field(ge=1, le=25, description="How many claim agents work at once")
]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
LineKind = Literal[
    "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: DecisionKind
    payout: float
    section: str
    reason: str
    decided_at: str
    signed_off_by: str | None
    signed_off_at: str | None


class Payment(BaseModel):
    amount: float
    paid_at: str
    signed_off_by: str | None
    signed_off_at: str | None


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    submitted_on: str
    status: Status
    decision: DecisionKind | None
    payout: float | None


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    status: Status
    thread_id: str | None
    evaluation_id: int | None
    decision: Decision | None
    payment: Payment | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    content: str
    created_at: str


class SectionTitle(BaseModel):
    document: str
    section: int
    title: str


class Section(SectionTitle):
    text: str


class SearchResult(SectionTitle):
    lines: list[str]


class StartRequest(BaseModel):
    thread_id: str = Field(min_length=1)


class StepRequest(BaseModel):
    kind: StepKind
    content: str = Field(min_length=1)


class DecisionRequest(BaseModel):
    decision: DecisionKind
    payout: float = Field(
        ge=0, description="In US dollars, 0 for a decline or referral"
    )
    section: str = Field(
        min_length=1, description="The section of the policy wording relied on"
    )
    reason: str = Field(
        min_length=1, description="Two or three sentences explaining the decision"
    )

    @model_validator(mode="after")
    def check_payout(self) -> Self:
        """An approval pays something, and a decline or referral pays nothing."""
        if self.decision == "approve" and self.payout == 0:
            raise ValueError("An approval needs a payout above zero")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("A decline or a referral has a payout of zero")
        return self


class PaymentRequest(BaseModel):
    amount: float = Field(gt=0, description="The approved payout in US dollars")


class FailureRequest(BaseModel):
    reason: str = Field(min_length=1, description="What went wrong")


class Run(BaseModel):
    run_id: int
    kind: RunKind
    agents: int
    model: str
    reasoning_effort: Effort
    eval_set: EvalSet | None
    tiny: bool | None
    status: RunStatus
    started_at: str
    finished_at: str | None
    version: int
    round_id: int | None
    stopped_because: str | None


class RunClaim(BaseModel):
    claim_id: str
    status: Status
    decision: DecisionKind | None
    payout: float | None
    started_at: str | None
    seconds: float
    cost: float


class HeldPayout(BaseModel):
    claim_id: str
    payout: float


class DispatchSummary(BaseModel):
    approved: int
    declined: int
    referred: int
    waiting_for_sign_off: list[HeldPayout]
    left_for_handler: list[str]
    in_progress: list[str]


class Dispatch(Run):
    cost: float
    run_seconds: float | None
    work_seconds: float
    claims: list[RunClaim]
    summary: DispatchSummary | None


class CreateDispatchRequest(BaseModel):
    agents: Agents
    version: int = Field(description="The current version of the configuration")


class StartDispatchRequest(BaseModel):
    agents: Agents


class StartEvaluationRequest(BaseModel):
    agents: Agents
    eval_set: EvalSet
    tiny: bool = Field(description="True for just the set's five tiny claims")


class CreateEvaluationRequest(StartEvaluationRequest):
    version: int = Field(description="The version of the configuration to use")
    round_id: int | None = Field(description="The round it is part of, or null")


class StopRunRequest(BaseModel):
    reason: str = Field(min_length=1, description="Why the run stopped")


class Measures(BaseModel):
    decision_accuracy: float
    accuracy: float
    grade: float | None
    cost_of_mistakes: float
    straight_through: float
    cost_per_claim: float
    seconds_per_claim: float
    run_seconds: float | None


class ScoredClaim(BaseModel):
    claim_id: str
    source_id: str
    status: Status
    handler_decision: DecisionKind
    handler_payout: float
    decision: DecisionKind | None
    payout: float | None
    reason: str | None
    right_decision: bool
    right: bool
    mistake_cost: float
    seconds: float
    cost: float
    grade: float | None
    letter: GradeLetter | None
    same_grounds: float | None
    same_section: float | None
    judge_cost: float


class ClaimToGrade(BaseModel):
    claim_id: str
    handler_decision: DecisionKind
    handler_reason: str
    handler_reference: str
    decision: DecisionKind | None
    reason: str | None
    section: str | None


class ClaimGrade(BaseModel):
    claim_id: str
    score: float | None
    letter: GradeLetter | None
    same_grounds: float | None
    same_section: float | None
    cost: float


class EvaluationSummary(Run):
    claim_count: int
    judge_cost: float
    measures: Measures


class Evaluation(EvaluationSummary):
    claims: list[ScoredClaim]


class TakeClaimsRequest(BaseModel):
    skip: list[str] = Field(
        description="Claims to leave out, such as those the agent's service is resuming"
    )


class ModelCallRequest(BaseModel):
    run_id: int | None = Field(description="The run the call was made in, or null")
    input_tokens: int = Field(ge=0, description="The prompt's tokens")
    output_tokens: int = Field(ge=0, description="The reply's tokens")
    cost: float = Field(ge=0, description="What OpenRouter charged, in US dollars")


class ModelCall(BaseModel):
    call_id: int
    claim_id: str
    run_id: int | None
    input_tokens: int
    output_tokens: int
    cost: float
    created_at: str


class WorkTimeRequest(BaseModel):
    run_id: int | None = Field(description="The run the work was done in, or null")
    started_at: str = Field(min_length=1, description="When the work started")
    seconds: float = Field(ge=0, description="How long the agent worked")


class WorkTime(BaseModel):
    work_id: int
    claim_id: str
    run_id: int | None
    started_at: str
    seconds: float


class PayoutLine(BaseModel):
    description: str = Field(min_length=1, description="What the item or expense is")
    amount: float = Field(
        ge=0,
        description="The total claimed for the line in US dollars, before any limits",
    )
    quantity: int = Field(
        ge=1,
        description="How many separate items the line holds, 1 for a single item."
        " A pair or a set is one item",
    )
    kind: LineKind
    nights: int = Field(ge=0, description="For a hotel, the number of nights, else 0")
    hours: float = Field(
        ge=0,
        description="For meals without receipts, the delay in hours, else 0",
    )


class PayoutRequest(BaseModel):
    policy_id: str
    benefit: Benefit
    lines: list[PayoutLine] = Field(
        description="The covered items and expenses, with any excluded ones left out"
    )
    paid_by_others: float = Field(
        ge=0,
        description="What a carrier, hotel or other party paid or refunded for the"
        " same loss, 0 if nothing",
    )


class CalculationStep(BaseModel):
    step: str
    amount: float


class Payout(BaseModel):
    calculation: list[CalculationStep]
    payout: float
    needs_sign_off: bool


class Objectives(BaseModel):
    accuracy: float = Field(ge=0, le=1, description="Floor on held-out accuracy")
    grade: float = Field(ge=0, le=3, description="Floor on the judge's grade")


class Margins(BaseModel):
    accuracy: float = Field(ge=0, le=1, description="A difference in accuracy")
    grade: float = Field(ge=0, le=3, description="A difference in the grade")
    cost_per_claim: float = Field(ge=0, description="A fraction of the old cost")
    seconds_per_claim: float = Field(ge=0, description="A fraction of the old time")


class SettingsValues(BaseModel):
    approval_limit: float = Field(ge=0, description="In US dollars")
    objectives: Objectives
    noise: Margins
    tolerance: Margins
    round_spending_limit: float = Field(gt=0, description="In US dollars")
    round_agents: Agents


class Settings(SettingsValues):
    changed_by: str | None
    changed_at: str


class AllowedModel(BaseModel):
    model: str
    reasoning_efforts: list[Effort]
    input_price: float
    output_price: float


class SeedCounts(BaseModel):
    claims: int
    held_out: int
    policies: int
    customers: int
    handlers: int


class RunConfiguration(BaseModel):
    version: int
    instructions: str
    model: str
    reasoning_effort: Effort


class DiffLine(BaseModel):
    kind: DiffKind
    text: str


class Scores(BaseModel):
    accuracy: float
    grade: float | None
    cost_per_claim: float
    seconds_per_claim: float


class VersionScores(BaseModel):
    evaluation: Scores | None
    held_out: Scores | None
    evaluation_runs: int
    held_out_runs: int


class VersionSummary(BaseModel):
    version: int
    model: str
    reasoning_effort: Effort
    based_on: int | None
    reason: str
    proposed_by: str
    approved_by: str
    approved_at: str
    round_id: int | None
    status: VersionStatus
    current: bool
    held_out: Scores | None


class ConfigurationVersion(VersionSummary):
    instructions: str
    model_before: str | None
    reasoning_effort_before: Effort | None
    diff: list[DiffLine]


class RecipeVersion(BaseModel):
    version: int
    recipe: str
    based_on: int | None
    reason: str
    proposed_by: str
    approved_by: str
    approved_at: str
    round_id: int | None
    diff: list[DiffLine]


class Proposal(BaseModel):
    proposal_id: int
    round_id: int
    kind: ProposalKind
    reason: str
    status: ProposalStatus
    decided_by: str | None
    decided_at: str | None
    rejection: str | None
    created_at: str
    model: str | None
    reasoning_effort: Effort | None
    model_before: str | None
    reasoning_effort_before: Effort | None
    diff: list[DiffLine]


class Round(BaseModel):
    round_id: int
    thread_id: str
    stage: RoundStage
    recipe_version: int
    settings: SettingsValues
    base_version: int
    tried_version: int | None
    reason: str | None
    scores_before: Scores | None
    scores_after: Scores | None
    verdict: VerdictKind | None
    why: str | None
    started_by: str
    started_at: str
    stopped_by: str | None
    finished_at: str | None
    cost: float
    evaluations_done: int
    proposals: list[Proposal]


class RoundBrief(BaseModel):
    round_id: int
    thread_id: str
    stage: RoundStage
    recipe: str
    agents: int
    configuration: RunConfiguration


class CreateRoundRequest(BaseModel):
    thread_id: str = Field(min_length=1, description="The improver's thread")
    started_by: str = Field(min_length=1, description="The handler who started it")


class RoundStageRequest(BaseModel):
    stage: Literal["first_evaluations", "improving"]


class ImproverCallRequest(BaseModel):
    input_tokens: int = Field(ge=0, description="The prompt's tokens")
    output_tokens: int = Field(ge=0, description="The reply's tokens")
    cost: float = Field(ge=0, description="What OpenRouter charged, in US dollars")


class ProposalRequest(BaseModel):
    kind: ProposalKind
    instructions: str | None = Field(description="A change's complete instructions")
    model: str | None = Field(description="A change's model")
    reasoning_effort: Effort | None = Field(description="A change's reasoning effort")
    recipe: str | None = Field(description="A new recipe, in full")
    reason: str = Field(min_length=1, description="Why this should help")

    @model_validator(mode="after")
    def check_kind(self) -> Self:
        """A change needs its configuration, and a recipe needs its text."""
        if self.kind == "recipe" and not self.recipe:
            raise ValueError("A recipe proposal needs the recipe")
        if self.kind == "change" and not (
            self.instructions and self.model and self.reasoning_effort
        ):
            raise ValueError("A change needs instructions, a model and an effort")
        return self


class DecideRequest(BaseModel):
    decision: DecisionOnProposal
    reason: str = Field(description="Why, which a rejection must say")

    @model_validator(mode="after")
    def check_reason(self) -> Self:
        """A rejection carries the handler's reason back to the improver."""
        if self.decision == "reject" and not self.reason.strip():
            raise ValueError("A rejection needs a reason")
        return self


class RecordDecisionRequest(DecideRequest):
    handler: str = Field(min_length=1, description="The handler who decided")


class EvaluationPermit(BaseModel):
    allowed: bool
    why: str
    configuration: RunConfiguration | None
    missing: list[EvalSet]


class VerdictResult(BaseModel):
    verdict: VerdictKind | None
    why: str | None
    version: int | None
    current_version: int
    before: Scores | None
    after: Scores | None


class MayStartClaim(BaseModel):
    may_start: bool
