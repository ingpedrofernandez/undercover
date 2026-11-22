import { expect, test } from "@playwright/test";
import {
  askedDecisions,
  createRound,
  finishRound,
  playEvaluation,
  recordProposal,
  recordProposalDecision,
  recordVerdict,
  setRoundStage,
  startedRuns,
} from "./api";

// This is the only file that opens rounds, and only one can be open, so its
// tests run in order. The version it tries is rolled back, because other specs
// create runs on version 1.
test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);

test("a senior handler starts a round", async ({ page, request }) => {
  await page.goto("/improvement");
  await page.getByRole("button", { name: "Start a round" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Start the round" }).click();
  await expect(dialog).toHaveCount(0);
  await expect
    .poll(async () => await startedRuns(request))
    .toContainEqual({ kind: "round", started_by: "Dana Whitfield" });
});

test("a handler approves a proposal played out through the API", async ({
  page,
  request,
}) => {
  const roundId = await createRound(request, "Dana Whitfield");
  for (const evalSet of ["evaluation", "held_out", "held_out"])
    await playEvaluation(request, roundId, 1, evalSet);
  await setRoundStage(request, roundId, "improving");
  const proposalId = await recordProposal(request, roundId);

  await page.goto("/improvement");
  const panel = page.locator("section", {
    has: page.getByRole("heading", {
      name: "A change is waiting for approval",
    }),
  });
  await expect(panel.getByText("A clearer rule for declines")).toBeVisible();
  await expect(panel.locator(".diff-added").first()).toBeVisible();
  await panel.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve" })
    .click();
  await expect
    .poll(async () => await askedDecisions(request))
    .toContainEqual({
      round_id: roundId,
      proposal_id: proposalId,
      decision: "approve",
      reason: "",
      handler: "Dana Whitfield",
    });

  await recordProposalDecision(request, roundId, proposalId);
  for (const evalSet of ["evaluation", "held_out", "held_out"])
    await playEvaluation(request, roundId, 2, evalSet);
  await recordVerdict(request, roundId);
  await finishRound(request, roundId);

  const row = page.getByRole("row").filter({
    has: page.getByRole("cell", { name: String(roundId), exact: true }),
  });
  await expect(row.getByText("Finished")).toBeVisible();
  await expect(row.getByText("Rolled back")).toBeVisible();
  await expect(
    row.getByText(/^Change approved by Dana Whitfield/),
  ).toBeVisible();
  await expect(
    page.getByRole("img", { name: /Held-out accuracy and grade/ }),
  ).toBeVisible();
});

test.describe("signed in as a handler who isn't senior", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("the page has no actions and the API refuses them", async ({ page }) => {
    await page.goto("/improvement");
    await page.getByLabel("Email").fill("marcus.oyelaran@undercover.example");
    await page.getByLabel("Password").fill("stand-in-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(
      page.getByText(/Marcus Oyelaran can follow the rounds/),
    ).toBeVisible();
    await expect(page.getByRole("heading", { name: "Rounds" })).toBeVisible();
    for (const name of ["Start a round", "Stop the round", "Approve", "Reject"])
      await expect(page.getByRole("button", { name })).toHaveCount(0);

    const statuses = await page.evaluate(async () => {
      const key = Object.keys(localStorage).find((name) =>
        name.endsWith("-auth-token"),
      );
      const session = JSON.parse(localStorage.getItem(key ?? "") ?? "{}") as {
        access_token: string;
      };
      const headers = {
        Authorization: `Bearer ${session.access_token}`,
        "Content-Type": "application/json",
      };
      const body = JSON.stringify({ decision: "approve", reason: "" });
      const answers = await Promise.all([
        fetch("/api/rounds/start", { method: "POST", headers }),
        fetch("/api/rounds/1/stop", { method: "POST", headers }),
        fetch("/api/rounds/1/proposals/1/decide", {
          method: "POST",
          headers,
          body,
        }),
      ]);
      return answers.map((answer) => answer.status);
    });
    expect(statuses).toEqual([403, 403, 403]);
  });
});
