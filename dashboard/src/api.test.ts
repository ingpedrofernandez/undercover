import { afterEach, expect, it, vi } from "vitest";
import { ApiError, api } from "./api";
import { Refusal, claim, stubApi } from "./testing";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("reads the backend's JSON", async () => {
  stubApi({ "GET /api/claims/CLM-1002": claim });
  expect((await api.getClaim("CLM-1002")).summary).toBe(claim.summary);
});

it("sends the access token when it reads", async () => {
  const fetchMock = stubApi({ "GET /api/claims/CLM-1002": claim });
  await api.getClaim("CLM-1002");
  expect(fetchMock.mock.calls[0]?.[1]?.headers).toEqual({
    Authorization: "Bearer test-token",
  });
});

it("raises the backend's reason for refusing", async () => {
  stubApi({ "GET /api/claims/CLM-1002": new Refusal(409, "Not now") });
  await expect(api.getClaim("CLM-1002")).rejects.toEqual(
    new ApiError(409, "Not now"),
  );
});

it("falls back to a general message when the reason isn't text", async () => {
  stubApi({ "GET /api/settings": new Refusal(422, [{ msg: "bad" }]) });
  await expect(api.getSettings()).rejects.toThrow("The request failed");
});

it.each([
  ["a web page instead of the backend", "<!doctype html>", 404],
  ["a page served as if it worked", "<!doctype html>", 200],
  ["a crash", "Internal Server Error", 500],
])("says the backend isn't available on %s", async (_, body, status) => {
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(body, { status })));
  await expect(api.getSignedInHandler()).rejects.toEqual(
    new ApiError(
      status,
      "The backend isn't available right now. Try again in a moment.",
    ),
  );
});
