import { beforeEach, vi } from "vitest";
import { setSignedIn } from "./fakeAuth";

vi.mock("./auth", () => import("./fakeAuth"));

beforeEach(() => {
  setSignedIn(true);
});
