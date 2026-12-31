import { accessToken, endSession } from "./auth";

export type Status =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "left_for_handler";
export type DecisionKind = "approve" | "decline" | "refer";
export type StepKind =
  "tool_call" | "tool_result" | "message" | "read" | "error";

export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  section: string;
  reason: string;
  decided_at: string;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Payment {
  amount: number;
  paid_at: string;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  status: Status;
  thread_id: string | null;
  evaluation_id: number | null;
  decision: Decision | null;
  payment: Payment | null;
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  status: string;
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  thread_id: string;
  kind: StepKind;
  content: string;
  created_at: string;
}

export type RunStatus = "running" | "finished" | "stopped";
export type Effort = "default" | "none" | "minimal" | "low" | "medium";
export type VersionStatus = "kept" | "testing" | "rolled_back" | "stopped";
export type DiffKind = "added" | "removed" | "unchanged";
export type GradeLetter = "F" | "C" | "B" | "A";
export type RoundStage =
  | "first_evaluations"
  | "improving"
  | "waiting_for_change"
  | "evaluating"
  | "verdict"
  | "waiting_for_recipe"
  | "finished"
  | "stopped";
export type DecisionOnProposal = "approve" | "reject";
export type EvalSet = "evaluation" | "held_out";

export interface Run {
  run_id: number;
  kind: "dispatch" | "evaluation";
  agents: number;
  model: string;
  reasoning_effort: Effort;
  eval_set: EvalSet | null;
  tiny: boolean | null;
  status: RunStatus;
  started_at: string;
  finished_at: string | null;
  version: number;
  round_id: number | null;
  stopped_because: string | null;
}

export interface RunClaim {
  claim_id: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
  started_at: string | null;
  seconds: number;
  cost: number;
}

export interface HeldPayout {
  claim_id: string;
  payout: number;
}

export interface DispatchSummary {
  approved: number;
  declined: number;
  referred: number;
  waiting_for_sign_off: HeldPayout[];
  left_for_handler: string[];
  in_progress: string[];
}

export interface Dispatch extends Run {
  cost: number;
  run_seconds: number | null;
  work_seconds: number;
  claims: RunClaim[];
  summary: DispatchSummary | null;
}

export interface Measures {
  decision_accuracy: number;
  accuracy: number;
  grade: number | null;
  cost_of_mistakes: number;
  straight_through: number;
  cost_per_claim: number;
  seconds_per_claim: number;
  run_seconds: number | null;
}

export interface ScoredClaim {
  claim_id: string;
  source_id: string;
  status: Status;
  handler_decision: DecisionKind;
  handler_payout: number;
  decision: DecisionKind | null;
  payout: number | null;
  reason: string | null;
  right_decision: boolean;
  right: boolean;
  mistake_cost: number;
  seconds: number;
  cost: number;
  grade: number | null;
  letter: GradeLetter | null;
  same_grounds: number | null;
  same_section: number | null;
  judge_cost: number;
}

export interface EvaluationSummary extends Run {
  claim_count: number;
  judge_cost: number;
  measures: Measures;
}

export interface Evaluation extends EvaluationSummary {
  claims: ScoredClaim[];
}

export interface Margins {
  accuracy: number;
  grade: number;
  cost_per_claim: number;
  seconds_per_claim: number;
}

export interface SettingsValues {
  approval_limit: number;
  objectives: { accuracy: number; grade: number };
  noise: Margins;
  tolerance: Margins;
  round_spending_limit: number;
  round_agents: number;
}

export interface Settings extends SettingsValues {
  changed_by: string | null;
  changed_at: string;
}

export interface AllowedModel {
  model: string;
  reasoning_efforts: Effort[];
  input_price: number;
  output_price: number;
}

export interface DiffLine {
  kind: DiffKind;
  text: string;
}

export interface Scores {
  accuracy: number;
  grade: number | null;
  cost_per_claim: number;
  seconds_per_claim: number;
}

export interface VersionSummary {
  version: number;
  model: string;
  reasoning_effort: Effort;
  based_on: number | null;
  reason: string;
  proposed_by: string;
  approved_by: string;
  approved_at: string;
  round_id: number | null;
  status: VersionStatus;
  current: boolean;
  held_out: Scores | null;
}

export interface ConfigurationVersion extends VersionSummary {
  instructions: string;
  model_before: string | null;
  reasoning_effort_before: Effort | null;
  diff: DiffLine[];
}

export interface RecipeVersion {
  version: number;
  recipe: string;
  based_on: number | null;
  reason: string;
  proposed_by: string;
  approved_by: string;
  approved_at: string;
  round_id: number | null;
  diff: DiffLine[];
}

export interface Proposal {
  proposal_id: number;
  round_id: number;
  kind: "change" | "recipe";
  reason: string;
  status: "waiting" | "approved" | "rejected" | "withdrawn";
  decided_by: string | null;
  decided_at: string | null;
  rejection: string | null;
  created_at: string;
  model: string | null;
  reasoning_effort: Effort | null;
  model_before: string | null;
  reasoning_effort_before: Effort | null;
  diff: DiffLine[];
}

export interface Round {
  round_id: number;
  thread_id: string;
  stage: RoundStage;
  recipe_version: number;
  settings: SettingsValues;
  base_version: number;
  tried_version: number | null;
  reason: string | null;
  scores_before: Scores | null;
  scores_after: Scores | null;
  verdict: "kept" | "rolled_back" | null;
  why: string | null;
  started_by: string;
  started_at: string;
  stopped_by: string | null;
  finished_at: string | null;
  cost: number;
  evaluations_done: number;
  proposals: Proposal[];
}

export interface SeedCounts {
  claims: number;
  held_out: number;
  policies: number;
  customers: number;
  handlers: number;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

// Reads a response's JSON. Without a backend behind it, a host answers with a
// web page instead, and a crash answers with plain text.
async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new ApiError(
      response.status,
      "The backend isn't available right now. Try again in a moment.",
    );
  }
}

async function request<T>(
  path: string,
  method = "GET",
  body?: object,
): Promise<T> {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${(await accessToken()) ?? ""}`,
  };
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method,
    headers,
    body: body && JSON.stringify(body),
  });
  if (response.status === 401) await endSession();
  if (!response.ok) {
    const { detail } = (await readJson(response)) as { detail?: unknown };
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : "The request failed",
    );
  }
  return (await readJson(response)) as T;
}

const post = <T>(path: string, body?: object) => request<T>(path, "POST", body);

const claimPath = (claimId: string) =>
  `/api/claims/${encodeURIComponent(claimId)}`;

export const api = {
  listClaims: () => request<ClaimSummary[]>("/api/claims"),
  getClaim: (claimId: string) => request<Claim>(claimPath(claimId)),
  listSteps: (claimId: string) =>
    request<Step[]>(`${claimPath(claimId)}/steps`),
  getPolicy: (policyId: string) =>
    request<Policy>(`/api/policies/${encodeURIComponent(policyId)}`),
  getClaimHistory: (customerId: string) =>
    request<PreviousClaim[]>(
      `/api/customers/${encodeURIComponent(customerId)}/claims`,
    ),
  getSettings: () => request<Settings>("/api/settings"),
  updateSettings: (values: SettingsValues) =>
    request<Settings>("/api/settings", "PUT", values),
  listModels: () => request<AllowedModel[]>("/api/models"),
  reseed: () => post<SeedCounts>("/api/reseed"),
  listRecipes: () => request<RecipeVersion[]>("/api/recipes"),
  listRounds: () => request<Round[]>("/api/rounds"),
  startRound: () => post<{ status: string }>("/api/rounds/start"),
  stopRound: (roundId: number) =>
    post<Round>(`/api/rounds/${String(roundId)}/stop`),
  decideProposal: (
    roundId: number,
    proposalId: number,
    decision: DecisionOnProposal,
    reason: string,
  ) =>
    post<{ status: string }>(
      `/api/rounds/${String(roundId)}/proposals/${String(proposalId)}/decide`,
      { decision, reason },
    ),
  listVersions: () => request<VersionSummary[]>("/api/versions"),
  getVersion: (version: number) =>
    request<ConfigurationVersion>(`/api/versions/${String(version)}`),
  getSignedInHandler: () => request<Handler>("/api/me"),
  getLatestDispatch: () => request<Dispatch | null>("/api/dispatches/latest"),
  startDispatch: (agents: number) =>
    post<{ status: string }>("/api/dispatches/start", { agents }),
  startEvaluation: (agents: number, evalSet: EvalSet, tiny: boolean) =>
    post<{ status: string }>("/api/evaluations/start", {
      agents,
      eval_set: evalSet,
      tiny,
    }),
  listEvaluations: () => request<EvaluationSummary[]>("/api/evaluations"),
  getEvaluation: (runId: number) =>
    request<Evaluation>(`/api/evaluations/${String(runId)}`),
  signOff: (claimId: string) => post<Claim>(`${claimPath(claimId)}/sign-off`),
};
