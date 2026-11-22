import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.unmock("./auth");

const client = vi.hoisted(() => ({
  signInWithPassword: vi.fn(),
  signOut: vi.fn(),
  getSession: vi.fn(),
  onAuthStateChange: vi.fn(),
}));

vi.mock("@supabase/supabase-js", () => ({
  createClient: () => ({ auth: client }),
}));

const { accessToken, endSession, signIn, signOut, watchSession } =
  await import("./auth");

beforeEach(() => {
  client.signOut.mockResolvedValue({ error: null });
});

afterEach(() => {
  vi.clearAllMocks();
});

it("signs in with the email and password", async () => {
  client.signInWithPassword.mockResolvedValue({ error: null });
  await signIn("dana@example.com", "secret");
  expect(client.signInWithPassword).toHaveBeenCalledWith({
    email: "dana@example.com",
    password: "secret",
  });
});

it("says plainly when the password is wrong", async () => {
  client.signInWithPassword.mockResolvedValue({ error: { status: 400 } });
  await expect(signIn("dana@example.com", "no")).rejects.toThrow(
    "That email or password isn't right.",
  );
});

it("says when sign-in isn't available", async () => {
  client.signInWithPassword.mockResolvedValue({ error: { status: 500 } });
  await expect(signIn("dana@example.com", "secret")).rejects.toThrow(
    "Sign-in isn't available right now",
  );
});

it("signs out of this browser only", async () => {
  await signOut();
  expect(client.signOut).toHaveBeenCalledWith({ scope: "local" });
});

it("reads the session's access token", async () => {
  client.getSession.mockResolvedValue({
    data: { session: { access_token: "a-token" } },
  });
  expect(await accessToken()).toBe("a-token");
});

it("tells a listener who is signed in, and when the backend ended it", async () => {
  const unsubscribe = vi.fn();
  client.onAuthStateChange.mockReturnValue({
    data: { subscription: { unsubscribe } },
  });
  const listener = vi.fn();
  const stop = watchSession(listener);
  const [[change]] = client.onAuthStateChange.mock.calls as [
    [(event: string, session: object | null) => void],
  ];

  change("SIGNED_IN", {});
  expect(listener).toHaveBeenLastCalledWith(true, false);

  await endSession();
  change("SIGNED_OUT", null);
  expect(listener).toHaveBeenLastCalledWith(false, true);

  change("SIGNED_OUT", null);
  expect(listener).toHaveBeenLastCalledWith(false, false);

  stop();
  expect(unsubscribe).toHaveBeenCalled();
});
