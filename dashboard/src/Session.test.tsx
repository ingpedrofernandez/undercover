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
import { api } from "./api";
import { setSignedIn } from "./fakeAuth";
import {
  Refusal,
  claim,
  dana,
  history,
  policy,
  stubApi,
  summary,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

function signInWith(password: string) {
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: dana.email },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: password },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

it.each([
  ["/", "Claims queue"],
  ["/scoreboard", "Scoreboard"],
  ["/claims/CLM-1002", claim.summary],
  ["/improvement", "Improvement"],
])(
  "shows the sign-in page at %s when signed out, and returns there",
  async (path, heading) => {
    setSignedIn(false);
    stubApi({
      "GET /api/claims": [summary],
      "GET /api/claims/CLM-1002": claim,
      "GET /api/claims/CLM-1002/steps": [],
      "GET /api/policies/POL-2002": policy,
      "GET /api/customers/CUS-3002/claims": history,
      "GET /api/evaluations": [],
      "GET /api/rounds": [],
      "GET /api/versions": [],
      "GET /api/recipes": [],
      "GET /api/dispatches/latest": null,
    });
    renderAt(path);
    expect(
      await screen.findByRole("heading", { name: "Sign in" }),
    ).toBeDefined();
    expect(screen.queryByRole("navigation")).toBeNull();

    signInWith("right");
    expect(
      await screen.findByRole("heading", { name: heading, level: 1 }),
    ).toBeDefined();
    expect(screen.queryByRole("heading", { name: "Sign in" })).toBeNull();
  },
);

it("shows a plain error for a wrong password", async () => {
  setSignedIn(false);
  stubApi({});
  renderAt("/");
  await screen.findByRole("heading", { name: "Sign in" });
  signInWith("wrong");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "That email or password isn't right.",
  );
  expect(screen.getByRole("button", { name: "Sign in" })).toHaveProperty(
    "disabled",
    false,
  );
});

it("shows who is signed in, and Sign out returns to the sign-in page", async () => {
  stubApi({ "GET /api/claims": [summary], "GET /api/dispatches/latest": null });
  renderAt("/");
  const header = within(await screen.findByRole("banner"));
  expect(header.getByText("Dana Whitfield")).toBeDefined();
  expect(header.getByText("Senior Claims Handler")).toBeDefined();
  fireEvent.click(header.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeDefined();
});

it("sends the access token on every action", async () => {
  const fetchMock = stubApi({
    "POST /api/dispatches/start": { status: "started" },
    "POST /api/evaluations/start": { status: "started" },
    "POST /api/claims/CLM-1002/sign-off": {},
  });
  await api.startDispatch(3);
  await api.startEvaluation(3, "evaluation", true);
  await api.signOff("CLM-1002");
  expect(fetchMock).toHaveBeenCalledTimes(3);
  for (const [, init] of fetchMock.mock.calls)
    expect((init?.headers as Record<string, string>).Authorization).toBe(
      "Bearer test-token",
    );
});

it("ends the session on a 401 and says to sign in again", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/dispatches/latest": null,
    "POST /api/dispatches/start": new Refusal(401, "Please sign in again"),
  });
  renderAt("/");
  await screen.findByRole("banner");
  await expect(api.startDispatch(3)).rejects.toThrow("Please sign in again");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Your session has ended. Please sign in again.",
  );
  expect(screen.getByRole("heading", { name: "Sign in" })).toBeDefined();
});

it("signs out someone who isn't a handler, saying why", async () => {
  stubApi({
    "GET /api/me": new Refusal(403, "x@example.com is not a claims handler"),
  });
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "x@example.com is not a claims handler",
  );
  expect(screen.getByRole("heading", { name: "Sign in" })).toBeDefined();
});

it("shows an error when the handler can't be loaded", async () => {
  stubApi({ "GET /api/me": new Refusal(500, "The backend is down") });
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The backend is down",
  );
});
