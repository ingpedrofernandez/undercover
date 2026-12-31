import {
  type APIRequestContext,
  type APIResponse,
  expect,
} from "@playwright/test";

// The tests stand in for the agent by calling the backend through the
// dashboard's proxy. Every call they make is here, and each must succeed,
// apart from payClaim, whose refusal a test checks. resumedClaims and
// startedRuns read what the stand-in for the agent's service was asked to do.

const AGENT_STAND_IN = "http://127.0.0.1:8003";

type Request = APIRequestContext;

// Sends the agent's key, as playwright.config.ts gives it to the backend.
const headers = { "X-API-Key": "stand-in-key" };
const agentPost = (request: Request, path: string, body?: { data: object }) =>
  request.post(path, { ...body, headers });

async function succeeds(response: Promise<APIResponse>): Promise<APIResponse> {
  const done = await response;
  expect(done.ok()).toBe(true);
  return done;
}

export const startClaim = (
  request: Request,
  claimId: string,
  threadId: string,
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/start`, {
      data: { thread_id: threadId },
    }),
  );

export const recordStep = (
  request: Request,
  claimId: string,
  kind: string,
  content: string,
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/steps`, {
      data: { kind, content },
    }),
  );

export const recordDecision = (
  request: Request,
  claimId: string,
  decision: {
    decision: string;
    payout: number;
    section: string;
    reason: string;
  },
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/decision`, { data: decision }),
  );

export const payClaim = (request: Request, claimId: string, amount: number) =>
  agentPost(request, `/api/claims/${claimId}/payment`, { data: { amount } });

export const recordFailure = (
  request: Request,
  claimId: string,
  reason: string,
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/failure`, { data: { reason } }),
  );

export async function resumedClaims(request: Request): Promise<string[]> {
  const response = await succeeds(request.get(`${AGENT_STAND_IN}/resumed`));
  return (await response.json()) as string[];
}

export async function startedRuns(
  request: Request,
): Promise<Record<string, unknown>[]> {
  const response = await succeeds(request.get(`${AGENT_STAND_IN}/started`));
  return (await response.json()) as Record<string, unknown>[];
}

export async function claimIds(request: Request): Promise<string[]> {
  const response = await succeeds(request.get("/api/claims", { headers }));
  const claims = (await response.json()) as { claim_id: string }[];
  return claims.map((claim) => claim.claim_id);
}

export async function createDispatch(request: Request, agents: number) {
  const response = await succeeds(
    agentPost(request, "/api/dispatches", {
      data: { agents, version: 1 },
    }),
  );
  return ((await response.json()) as { run_id: number }).run_id;
}

export const takeClaims = (request: Request, runId: number, skip: string[]) =>
  succeeds(
    agentPost(request, `/api/runs/${String(runId)}/claims`, { data: { skip } }),
  );

export const recordModelCall = (
  request: Request,
  claimId: string,
  runId: number,
  cost: number,
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/model-calls`, {
      data: { run_id: runId, input_tokens: 1200, output_tokens: 80, cost },
    }),
  );

export const recordWorkTime = (
  request: Request,
  claimId: string,
  runId: number,
  seconds: number,
) =>
  succeeds(
    agentPost(request, `/api/claims/${claimId}/work-times`, {
      data: { run_id: runId, started_at: new Date().toISOString(), seconds },
    }),
  );

export const finishRun = (request: Request, runId: number) =>
  succeeds(agentPost(request, `/api/runs/${String(runId)}/finish`));

export async function createEvaluation(
  request: Request,
  evalSet: string,
  tiny: boolean,
  agents: number,
) {
  const response = await succeeds(
    agentPost(request, "/api/evaluations", {
      data: {
        agents,
        eval_set: evalSet,
        tiny,
        version: 1,
        round_id: null,
      },
    }),
  );
  return ((await response.json()) as { run_id: number }).run_id;
}

export async function askedDecisions(
  request: Request,
): Promise<Record<string, unknown>[]> {
  const response = await succeeds(request.get(`${AGENT_STAND_IN}/decided`));
  return (await response.json()) as Record<string, unknown>[];
}

export async function createRound(request: Request, startedBy: string) {
  const response = await succeeds(
    agentPost(request, "/api/rounds", {
      data: { thread_id: `e2e-${String(Date.now())}`, started_by: startedBy },
    }),
  );
  return ((await response.json()) as { round_id: number }).round_id;
}

export const setRoundStage = (
  request: Request,
  roundId: number,
  stage: string,
) =>
  succeeds(
    agentPost(request, `/api/rounds/${String(roundId)}/stage`, {
      data: { stage },
    }),
  );

// Plays out one whole evaluation in a round: the agent declines every claim.
export async function playEvaluation(
  request: Request,
  roundId: number,
  version: number,
  evalSet: string,
) {
  const created = await succeeds(
    agentPost(request, "/api/evaluations", {
      data: {
        agents: 25,
        eval_set: evalSet,
        tiny: false,
        version,
        round_id: roundId,
      },
    }),
  );
  const { run_id: runId } = (await created.json()) as { run_id: number };
  const taken = await takeClaims(request, runId, []);
  for (const claimId of (await taken.json()) as string[]) {
    await startClaim(request, claimId, `e2e-${claimId}`);
    await recordDecision(request, claimId, {
      decision: "decline",
      payout: 0,
      section: "Section 5, Baggage and Personal Effects",
      reason: "The agent's reason to decline.",
    });
    await recordModelCall(request, claimId, runId, 0.0001);
  }
  await finishRun(request, runId);
}

export async function recordProposal(request: Request, roundId: number) {
  const response = await succeeds(
    agentPost(request, `/api/rounds/${String(roundId)}/proposals`, {
      data: {
        kind: "change",
        instructions: "Name the exclusion when you decline a claim.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
        recipe: null,
        reason: "A clearer rule for declines",
      },
    }),
  );
  return ((await response.json()) as { proposal_id: number }).proposal_id;
}

export const recordProposalDecision = (
  request: Request,
  roundId: number,
  proposalId: number,
) =>
  succeeds(
    agentPost(
      request,
      `/api/rounds/${String(roundId)}/proposals/${String(proposalId)}/decision`,
      {
        data: { decision: "approve", reason: "", handler: "Dana Whitfield" },
      },
    ),
  );

export const recordVerdict = (request: Request, roundId: number) =>
  succeeds(agentPost(request, `/api/rounds/${String(roundId)}/verdict`));

export const finishRound = (request: Request, roundId: number) =>
  succeeds(agentPost(request, `/api/rounds/${String(roundId)}/finish`));
