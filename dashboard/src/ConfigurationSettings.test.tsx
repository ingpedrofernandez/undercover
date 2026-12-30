import {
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
  AllowedModel,
  ConfigurationVersion,
  SeedCounts,
  Settings,
  VersionSummary,
} from "./api";
import { Refusal, marcus, stubApi } from "./testing";
import { chooseTheme, savedTheme } from "./theme";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  chooseTheme("system");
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
  tolerance: { ...margins, cost_per_claim: 1, seconds_per_claim: 0.25 },
  round_spending_limit: 0.5,
  round_agents: 25,
  changed_by: null,
  changed_at: "2026-11-22T10:00:00+00:00",
};

const models: AllowedModel[] = [
  {
    model: "openai/gpt-6-luna",
    reasoning_efforts: ["none", "low", "medium"],
    input_price: 0.1,
    output_price: 0.5,
  },
];

const first: VersionSummary = {
  version: 1,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  based_on: null,
  reason: "The claim agent as it was first built",
  proposed_by: "UnderCover",
  approved_by: "UnderCover",
  approved_at: "2026-11-22T10:00:00+00:00",
  round_id: null,
  status: "rolled_back",
  current: false,
  held_out: null,
};

const second: VersionSummary = {
  ...first,
  version: 2,
  model: "google/gemini-3.5-flash-lite",
  reasoning_effort: "minimal",
  based_on: 1,
  reason: "Declines need the exclusion named",
  proposed_by: "Improver",
  approved_by: "Dana Whitfield",
  round_id: 1,
  status: "kept",
  current: true,
};

const detail = (
  version: VersionSummary,
  changes: Partial<ConfigurationVersion>,
): ConfigurationVersion => ({
  ...version,
  instructions: `Instructions of version ${String(version.version)}`,
  model_before: null,
  reasoning_effort_before: null,
  diff: [],
  ...changes,
});

const versionRoutes = {
  "GET /api/versions": [second, first],
  "GET /api/versions/2": detail(second, {
    model_before: "openai/gpt-6-luna",
    reasoning_effort_before: "low",
    diff: [
      { kind: "unchanged", text: "Keep this line" },
      { kind: "removed", text: "An old rule" },
      { kind: "added", text: "A new rule" },
    ],
  }),
  "GET /api/versions/1": detail(first, {
    diff: [{ kind: "added", text: "The first line" }],
  }),
};

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const settingsRoutes = {
  "GET /api/settings": settings,
  "GET /api/models": models,
};

it("shows the current version, every version and the selected diff", async () => {
  stubApi(versionRoutes);
  renderAt("/configuration");
  const heading = await screen.findByRole("heading", {
    name: "Current version",
  });
  const section = heading.closest("section");
  if (!section) throw new Error("The heading has no panel");
  const current = within(section);
  expect(await current.findByText("Instructions of version 2")).toBeDefined();
  expect(current.getByText("google/gemini-3.5-flash-lite")).toBeDefined();

  const table = within(screen.getByRole("table"));
  expect(table.getByText("Kept")).toBeDefined();
  expect(table.getByText("Rolled back")).toBeDefined();

  const diff = await screen.findByRole("list", {
    name: "What version 2 changed",
  });
  expect(within(diff).getByText("A new rule").closest("li")?.className).toBe(
    "diff-added",
  );
  expect(within(diff).getByText("An old rule").closest("li")?.className).toBe(
    "diff-removed",
  );
  expect(within(diff).getByText("Added:")).toBeDefined();
  expect(screen.getByText("openai/gpt-6-luna (low)")).toBeDefined();
});

it("shows another version's diff when it is selected, with no way to edit", async () => {
  stubApi(versionRoutes);
  renderAt("/configuration");
  fireEvent.click(await screen.findByRole("button", { name: "Version 1" }));
  const diff = await screen.findByRole("list", {
    name: "What version 1 changed",
  });
  expect(within(diff).getByText("The first line")).toBeDefined();
  expect(screen.getByText("First version")).toBeDefined();
  const main = within(screen.getByRole("main"));
  expect(main.queryByRole("textbox")).toBeNull();
  expect(main.queryByRole("button", { name: /save|edit/i })).toBeNull();
});

it("says what to do when the versions can't load", async () => {
  stubApi({ "GET /api/versions": new Refusal(500, "The backend is down") });
  renderAt("/configuration");
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The backend is down");
  expect(alert.textContent).toContain("Refresh the page");
});

it("shows every setting with its unit and the models read only", async () => {
  stubApi(settingsRoutes);
  renderAt("/settings");
  const limit = await screen.findByLabelText(/Approval limit/);
  expect(limit).toHaveProperty("value", "1000");
  expect(screen.getByLabelText(/Floor on held-out accuracy/)).toHaveProperty(
    "value",
    "60",
  );
  expect(screen.getByLabelText(/Tolerance on cost per claim/)).toHaveProperty(
    "value",
    "100",
  );
  expect(screen.getByLabelText(/Noise on the grade/)).toHaveProperty(
    "value",
    "0.15",
  );
  expect(screen.getByLabelText(/Claim agents at once/)).toHaveProperty(
    "value",
    "25",
  );
  expect(screen.getAllByText("$")).toHaveLength(2);
  expect(screen.getByText("These are the starting values.")).toBeDefined();
  const row = await screen.findByRole("row", { name: /gpt-6-luna/ });
  expect(within(row).getByText("none, low, medium")).toBeDefined();
  expect(within(row).getByText("$0.10")).toBeDefined();
  expect(within(row).queryByRole("spinbutton")).toBeNull();
});

it("a senior handler saves through the confirmation dialog", async () => {
  const routes: Record<string, unknown> = { ...settingsRoutes };
  const fetchMock = stubApi(routes);
  renderAt("/settings");
  const limit = await screen.findByLabelText(/Spending limit per round/);
  const save = screen.getByRole("button", { name: "Save changes" });
  expect(save).toHaveProperty("disabled", true);

  fireEvent.change(limit, { target: { value: "0.75" } });
  fireEvent.click(save);
  const dialog = within(await screen.findByRole("dialog"));
  expect(
    dialog.getByText("Spending limit per round: $0.50 to $0.75"),
  ).toBeDefined();

  const changed = {
    ...settings,
    round_spending_limit: 0.75,
    changed_by: "Dana Whitfield",
    changed_at: "2026-11-22T11:00:00+00:00",
  };
  routes["PUT /api/settings"] = changed;
  routes["GET /api/settings"] = changed;
  fireEvent.click(dialog.getByRole("button", { name: "Save settings" }));
  expect(
    await screen.findByText(/Last changed by Dana Whitfield/),
  ).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
  const [, init] =
    fetchMock.mock.calls.find(([, request]) => request?.method === "PUT") ?? [];
  const sent = JSON.parse(init?.body as string) as Settings;
  expect(sent.round_spending_limit).toBeCloseTo(0.75);
  expect(sent.objectives.accuracy).toBeCloseTo(0.6);
  expect(sent.tolerance.cost_per_claim).toBeCloseTo(1);
});

it("keeps the dialog open and says why when saving is refused", async () => {
  const routes: Record<string, unknown> = {
    ...settingsRoutes,
    "PUT /api/settings": new Refusal(403, "Only a senior handler can"),
  };
  stubApi(routes);
  renderAt("/settings");
  fireEvent.change(await screen.findByLabelText(/Approval limit/), {
    target: { value: "2000" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  const dialog = within(await screen.findByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: "Save settings" }));
  expect((await dialog.findByRole("alert")).textContent).toBe(
    "Only a senior handler can",
  );
  fireEvent.click(dialog.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("shows anyone else the values and why they can't change them", async () => {
  stubApi({ ...settingsRoutes, "GET /api/me": marcus });
  renderAt("/settings");
  const limit = await screen.findByLabelText(/Approval limit/);
  expect(limit).toHaveProperty("disabled", true);
  expect(
    screen.getByText(/Marcus Oyelaran can see these settings/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
});

const seeded: SeedCounts = {
  claims: 25,
  held_out: 25,
  policies: 50,
  customers: 49,
  handlers: 3,
};

async function confirmReset() {
  fireEvent.click(
    await screen.findByRole("button", { name: "Reset the data" }),
  );
  const dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByText(/This can't be undone/)).toBeDefined();
  fireEvent.click(dialog.getByRole("button", { name: "Reset the data" }));
  return dialog;
}

it("a senior handler resets the data through the confirmation dialog", async () => {
  const fetchMock = stubApi({
    ...settingsRoutes,
    "POST /api/reseed": seeded,
  });
  renderAt("/settings");
  await confirmReset();
  expect(
    await screen.findByText(
      "The data was reset. 25 claims are back in the queue.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
  const settingsLoads = fetchMock.mock.calls.filter(
    ([path]) => path === "/api/settings",
  );
  expect(settingsLoads).toHaveLength(2);
});

it("keeps the reset dialog open and says why when it is refused", async () => {
  stubApi({
    ...settingsRoutes,
    "POST /api/reseed": new Refusal(409, "Run 3 is still running"),
  });
  renderAt("/settings");
  const dialog = await confirmReset();
  expect((await dialog.findByRole("alert")).textContent).toBe(
    "Run 3 is still running",
  );
});

it("tells anyone else why they can't reset the data", async () => {
  stubApi({ ...settingsRoutes, "GET /api/me": marcus });
  renderAt("/settings");
  expect(
    await screen.findByText(/Marcus Oyelaran can't reset the data/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Reset the data" })).toBeNull();
});

it("switches the theme and remembers it", async () => {
  stubApi(settingsRoutes);
  renderAt("/settings");
  fireEvent.click(await screen.findByRole("radio", { name: "Dark" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(savedTheme()).toBe("dark");
  fireEvent.click(screen.getByRole("radio", { name: "Same as this computer" }));
  expect(document.documentElement.dataset.theme).toBeUndefined();
  expect(savedTheme()).toBe("system");
});
