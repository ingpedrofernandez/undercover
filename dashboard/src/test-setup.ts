import { beforeEach, vi } from "vitest";
import { setSignedIn } from "./fakeAuth";

vi.mock("./auth", () => import("./fakeAuth"));

// jsdom has no modal dialogs.
HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
  this.open = true;
};

beforeEach(() => {
  setSignedIn(true);
});
