import { createContext, useContext } from "react";
import type { Handler } from "./api";

export interface Session {
  signedIn?: boolean;
  handler?: Handler;
  notice?: string;
  error?: Error;
  signOut: () => void;
}

export const SessionContext = createContext<Session>({
  signOut: () => undefined,
});

export const useSession = () => useContext(SessionContext);

// The signed-in handler, on a page that only shows once there is one.
export function useHandler(): Handler {
  const { handler } = useSession();
  if (!handler) throw new Error("This page needs a signed-in handler");
  return handler;
}
