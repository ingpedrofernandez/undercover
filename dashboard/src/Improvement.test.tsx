import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type {
  Proposal,
  RecipeVersion,
  Round,
  Scores,
  Settings,
  VersionSummary,
} from "./api";
import { Refusal, marcus, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const margins = {
  accuracy: 0.1,
  grade: 0.15,
  cost_per_claim: 0.15,
  seconds_per_claim: 0.15,
};

const settings: Settings = {
  approval_limit: 1000,
  objectives: { accuracy: 0.6, grade: 1 },
  noise: margins,
  tolerance: margins,
  round_spending_limit: 0.5,
  round_agents: 25,
  changed_by: null,
  changed_at: "2026-11-22T10:00:00+00:00",
};

const before: Scores = {
  accuracy: 0.6,
  grade: 1.5,
  cost_per_claim: 0.002,
  seconds_per_claim: 40,
};
const after: Scores = { ...before, accuracy: 0.84, grade: 2.1 };

const change: Proposal = {
  proposal_id: 5,
  round_id: 3,
  kind: "change",
  reason: "Declines should name the exclusion",
  status: "waiting",
  decided_by: null,
  decided_at: null,
  rejection: null,
  created_at: "2026-11-22T10:05:00+00:00",
  model: "google/gemini-3.5-flash-lite",
  reasoning_effort: "minimal",
  model_before: "openai/gpt-6-luna",
  reasoning_effort_before: "low",
  diff: [
    { kind: "unchanged", text: "Keep this line" },
    { kind: "removed", text: "An old rule" },
    { kind: "added", text: "A new rule" },
  ],
};

const round: Round = {
  round_id: 3,
  thread_id: "thread-3",
  stage: "improving",
  recipe_version: 1,
  settings,
  base_version: 1,
  tried_version: null,
  reason: null,
  scores_before: before,
  scores_after: null,
  verdict: null,
  why: null,
  started_by: "Dana Whitfield",
  started_at: "2026-11-22T10:00:00+00:00",
  stopped_by: null,
  finished_at: null,
  cost: 0.0123,
  evaluations_done: 0,
  proposals: [],
};

const first: VersionSummary = {
  version: 1,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  based_on: null,
  reason: "First",
  proposed_by: "UnderCover",
  approved_by: "UnderCover",
  approved_at: "2026-11-22T10:00:00+00:00",
  round_id: null,
  status: "kept",
  current: false,
  held_out: before,
};

const recipe: RecipeVersion = {
  version: 1,
  recipe: "1. Read the results.",
  based_on: null,
  reason: "The first recipe",
  proposed_by: "UnderCover",
  approved_by: "UnderCover",
  approved_at: "2026-11-22T10:00:00+00:00",
  round_id: null,
  diff: [{ kind: "added", text: "1. Read the results." }],
};

function show(routes: Record<string, unknown>) {
  const all: Record<string, unknown> = {
    "GET /api/rounds": [],
    "GET /api/versions": [first],
    "GET /api/recipes": [recipe],
    "GET /api/settings": settings,
    ...routes,
  };
  const fetchMock = stubApi(all);
  render(
    <MemoryRouter initialEntries={["/improvement"]}>
      <App />
    </MemoryRouter>,
  );
  return { routes: all, fetchMock };
}

function sent(fetchMock: ReturnType<typeof stubApi>, path: string) {
  return fetchMock.mock.calls.filter(
    ([called, init]) => called === path && init?.method === "POST",
  );
}

it("starts a round through the dialog", async () => {
  const { routes, fetchMock } = show({
    "POST /api/rounds/start": { status: "started" },
  });
  fireEvent.click(await screen.findByRole("button", { name: "Start a round" }));
  const dialog = within(await screen.findByRole("dialog"));
  routes["GET /api/rounds"] = [round];
  fireEvent.click(dialog.getByRole("button", { name: "Start the round" }));
  expect(
    await screen.findByRole("button", { name: "Stop the round" }),
  ).toBeDefined();
  expect(sent(fetchMock, "/api/rounds/start")).toHaveLength(1);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("says what is running when a start is refused", async () => {
  show({
    "POST /api/rounds/start": new Refusal(409, "A dispatch is already running"),
  });
  fireEvent.click(await screen.findByRole("button", { name: "Start a round" }));
  const dialog = within(await screen.findByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: "Start the round" }));
  expect((await dialog.findByRole("alert")).textContent).toBe(
    "A dispatch is already running",
  );
});

it("stops an open round through the dialog", async () => {
  const { routes, fetchMock } = show({
    "GET /api/rounds": [round],
    "POST /api/rounds/3/stop": { ...round, stage: "stopped" },
  });
  fireEvent.click(
    await screen.findByRole("button", { name: "Stop the round" }),
  );
  const dialog = within(await screen.findByRole("dialog"));
  routes["GET /api/rounds"] = [{ ...round, stage: "stopped" }];
  fireEvent.click(dialog.getByRole("button", { name: "Stop the round" }));
  expect(
    await screen.findByRole("button", { name: "Start a round" }),
  ).toBeDefined();
  expect(sent(fetchMock, "/api/rounds/3/stop")).toHaveLength(1);
});

it.each([
  ["first_evaluations", 0, "First evaluations (1 of 3)"],
  ["first_evaluations", 1, "First evaluations (2 of 3)"],
  ["first_evaluations", 2, "First evaluations (3 of 3)"],
  ["improving", 3, "Improver working"],
  ["waiting_for_change", 3, "Change waiting for approval"],
  ["evaluating", 0, "Evaluations (1 of 3)"],
  ["evaluating", 2, "Evaluations (3 of 3)"],
  ["verdict", 3, "Verdict"],
  ["waiting_for_recipe", 3, "Recipe waiting for approval"],
] as const)(
  "shows the stage %s after %i evaluations",
  async (stage, done, text) => {
    show({
      "GET /api/rounds": [{ ...round, stage, evaluations_done: done }],
    });
    const steps = await screen.findByRole("list", {
      name: "Where this round has got to",
    });
    const current = steps.querySelector("[aria-current='step']");
    expect(current?.textContent).toContain(text);
  },
);

it("shows a waiting change with its diff, model and effort", async () => {
  show({
    "GET /api/rounds": [
      { ...round, stage: "waiting_for_change", proposals: [change] },
    ],
  });
  const panel = within(
    (
      await screen.findByRole("heading", {
        name: "A change is waiting for approval",
      })
    ).closest("section") ?? document.body,
  );
  expect(panel.getByText("Declines should name the exclusion")).toBeDefined();
  expect(panel.getByText("openai/gpt-6-luna (low)")).toBeDefined();
  expect(
    panel.getByText("google/gemini-3.5-flash-lite (minimal)"),
  ).toBeDefined();
  const added = panel.getByText("A new rule").closest("li");
  expect(added?.className).toBe("diff-added");
  expect(added?.textContent).toContain("Added:");
  const removed = panel.getByText("An old rule").closest("li");
  expect(removed?.className).toBe("diff-removed");
  expect(removed?.textContent).toContain("Removed:");
});

it("shows a waiting recipe in the same diff view", async () => {
  const recipeProposal: Proposal = {
    ...change,
    kind: "recipe",
    model: null,
    reasoning_effort: null,
    model_before: null,
    reasoning_effort_before: null,
  };
  show({
    "GET /api/rounds": [
      { ...round, stage: "waiting_for_recipe", proposals: [recipeProposal] },
    ],
  });
  expect(
    await screen.findByRole("heading", {
      name: "A new recipe is waiting for approval",
    }),
  ).toBeDefined();
  expect(
    screen.getByRole("list", { name: "The proposed recipe" }),
  ).toBeDefined();
  expect(screen.queryByText("Model and effort proposed")).toBeNull();
});

const waitingRound = {
  ...round,
  stage: "waiting_for_change",
  proposals: [change],
};
const DECIDE = "/api/rounds/3/proposals/5/decide";

it("asks for confirmation before approving", async () => {
  const { routes, fetchMock } = show({
    "GET /api/rounds": [waitingRound],
    [`POST ${DECIDE}`]: { status: "accepted" },
  });
  fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
  expect(sent(fetchMock, DECIDE)).toHaveLength(0);
  const dialog = within(await screen.findByRole("dialog"));
  routes["GET /api/rounds"] = [{ ...round, stage: "evaluating" }];
  fireEvent.click(dialog.getByRole("button", { name: "Approve" }));
  expect(await screen.findByText("Evaluations (1 of 3)")).toBeDefined();
  const [[, init]] = sent(fetchMock, DECIDE);
  expect(JSON.parse(init?.body as string)).toEqual({
    decision: "approve",
    reason: "",
  });
});

it("needs a reason to reject", async () => {
  const { fetchMock } = show({
    "GET /api/rounds": [waitingRound],
    [`POST ${DECIDE}`]: { status: "accepted" },
  });
  fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
  const dialog = within(await screen.findByRole("dialog"));
  const confirm = dialog.getByRole("button", { name: "Reject" });
  expect(confirm).toHaveProperty("disabled", true);
  fireEvent.change(dialog.getByRole("textbox"), {
    target: { value: "  Too broad  " },
  });
  expect(confirm).toHaveProperty("disabled", false);
  fireEvent.click(confirm);
  await vi.waitFor(() => {
    expect(sent(fetchMock, DECIDE)).toHaveLength(1);
  });
  const [[, init]] = sent(fetchMock, DECIDE);
  expect(JSON.parse(init?.body as string)).toEqual({
    decision: "reject",
    reason: "Too broad",
  });
});

it("shows a refusal and keeps the proposal", async () => {
  show({
    "GET /api/rounds": [waitingRound],
    [`POST ${DECIDE}`]: new Refusal(409, "A dispatch is already running"),
  });
  fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
  const dialog = within(await screen.findByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: "Approve" }));
  expect((await dialog.findByRole("alert")).textContent).toBe(
    "A dispatch is already running",
  );
  fireEvent.click(dialog.getByRole("button", { name: "Cancel" }));
  expect(
    screen.getByRole("heading", { name: "A change is waiting for approval" }),
  ).toBeDefined();
});

const finished: Round = {
  ...round,
  round_id: 2,
  stage: "finished",
  tried_version: 2,
  reason: "A general rule",
  scores_after: after,
  verdict: "kept",
  why: "accuracy improved",
  finished_at: "2026-11-22T10:30:00+00:00",
  proposals: [
    {
      ...change,
      proposal_id: 1,
      round_id: 2,
      status: "rejected",
      decided_by: "Dana Whitfield",
      decided_at: "2026-11-22T10:06:00+00:00",
      rejection: "Too broad",
    },
    {
      ...change,
      proposal_id: 2,
      round_id: 2,
      status: "approved",
      decided_by: "Dana Whitfield",
      decided_at: "2026-11-22T10:08:00+00:00",
    },
  ],
};

it("lists the rounds newest first with what each did", async () => {
  const nothing: Round = {
    ...round,
    round_id: 1,
    stage: "finished",
    scores_before: before,
    proposals: [],
  };
  const stopped: Round = {
    ...round,
    round_id: 4,
    stage: "stopped",
    stopped_by: "Dana Whitfield",
    proposals: [],
  };
  show({ "GET /api/rounds": [stopped, finished, nothing] });
  const table = within(
    (await screen.findByRole("heading", { name: "Rounds" })).closest(
      "section",
    ) ?? document.body,
  );
  const [, newest, middle, oldest] = await table.findAllByRole("row");
  expect(within(newest).getByText("Stopped before its verdict")).toBeDefined();
  expect(within(middle).getByText("Kept")).toBeDefined();
  expect(within(middle).getByText("accuracy improved")).toBeDefined();
  expect(within(middle).getByText("60% to 84%")).toBeDefined();
  expect(within(middle).getByText("1.50 of 3 to 2.10 of 3")).toBeDefined();
  expect(within(middle).getByText("v2")).toBeDefined();
  expect(within(middle).getByText("$0.0123")).toBeDefined();
  expect(
    within(middle).getByText(
      /^Change rejected by Dana Whitfield at .*Too broad$/,
    ),
  ).toBeDefined();
  expect(
    within(middle).getByText(/^Change approved by Dana Whitfield at /),
  ).toBeDefined();
  expect(within(oldest).getByText("No version tried")).toBeDefined();
});

it("charts each version tried with its verdict and a text alternative", async () => {
  const rolled: VersionSummary = {
    ...first,
    version: 2,
    status: "rolled_back",
    held_out: { ...before, accuracy: 0.5, grade: null },
  };
  const kept: VersionSummary = {
    ...first,
    version: 3,
    status: "kept",
    current: true,
    held_out: after,
  };
  show({ "GET /api/versions": [kept, rolled, first] });
  const chart = await screen.findByRole("img", {
    name: /Held-out accuracy and grade/,
  });
  expect(chart.querySelectorAll("circle.mark-kept")).toHaveLength(4);
  expect(chart.querySelectorAll("path.mark-rolled-back")).toHaveLength(1);
  expect(within(chart).getByText("No grade")).toBeDefined();
  const text = chart.querySelector("desc")?.textContent ?? "";
  expect(text).toContain("Version 1, Kept: accuracy 60%, grade 1.50 of 3.");
  expect(text).toContain(
    "Version 2, Rolled back: accuracy 50%, grade Not graded.",
  );
  expect(text).toContain("Version 3, Kept: accuracy 84%, grade 2.10 of 3.");
  expect(screen.getByText("Rolled back")).toBeDefined();
});

it("says when no version has scores yet", async () => {
  show({ "GET /api/versions": [{ ...first, held_out: null }] });
  expect(
    await screen.findByText(/No version has held-out scores yet/),
  ).toBeDefined();
});

it("shows the recipe's versions and their diffs", async () => {
  const second: RecipeVersion = {
    ...recipe,
    version: 2,
    based_on: 1,
    reason: "A better recipe",
    approved_by: "Dana Whitfield",
    diff: [{ kind: "added", text: "2. Think first." }],
  };
  show({ "GET /api/recipes": [second, recipe] });
  expect(
    await screen.findByRole("list", { name: "What recipe 2 changed" }),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Recipe 1" }));
  expect(
    await screen.findByRole("list", { name: "What recipe 1 changed" }),
  ).toBeDefined();
});

it("shows someone who isn't senior everything but the actions", async () => {
  show({
    "GET /api/me": marcus,
    "GET /api/rounds": [waitingRound],
  });
  expect(
    await screen.findByText(/Marcus Oyelaran can follow the rounds/),
  ).toBeDefined();
  expect(
    await screen.findByRole("heading", {
      name: "A change is waiting for approval",
    }),
  ).toBeDefined();
  expect(
    screen.getByText(/Marcus Oyelaran can read this proposal/),
  ).toBeDefined();
  for (const name of ["Start a round", "Stop the round", "Approve", "Reject"])
    expect(screen.queryByRole("button", { name })).toBeNull();
});

it("says what to do with no rounds", async () => {
  show({});
  expect(
    await screen.findByText(/Start a round to have the improver/),
  ).toBeDefined();
});

it("tells someone who isn't senior who can start the first round", async () => {
  show({ "GET /api/me": marcus });
  expect(
    await screen.findByText(/A senior handler can start the first one/),
  ).toBeDefined();
});

it("says what to do when the rounds can't load", async () => {
  show({ "GET /api/rounds": new Refusal(500, "The backend is down") });
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The backend is down");
  expect(alert.textContent).toContain("Refresh the page");
});

it("keeps the page in place as it refreshes", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { routes } = show({ "GET /api/rounds": [waitingRound] });
  const heading = await screen.findByRole("heading", {
    name: "A change is waiting for approval",
  });
  fireEvent.click(screen.getByRole("button", { name: "Reject" }));
  const box = within(await screen.findByRole("dialog")).getByRole("textbox");
  fireEvent.change(box, { target: { value: "Half a thought" } });
  routes["GET /api/rounds"] = [{ ...waitingRound, cost: 0.02 }];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(
    screen.getByRole("heading", { name: "A change is waiting for approval" }),
  ).toBe(heading);
  expect(
    within(screen.getByRole("dialog")).getByRole("textbox"),
  ).toHaveProperty("value", "Half a thought");
});
