import { type ReactNode, useEffect, useMemo, useState } from "react";
import { ApiError, api, type Handler } from "./api";
import { signOut, watchSession } from "./auth";
import { type Session, SessionContext } from "./sessionContext";

const SESSION_ENDED = "Your session has ended. Please sign in again.";

export function SessionProvider({
  children,
}: Readonly<{ children: ReactNode }>) {
  const [signedIn, setSignedIn] = useState<boolean>();
  const [handler, setHandler] = useState<Handler>();
  const [notice, setNotice] = useState<string>();
  const [error, setError] = useState<Error>();

  useEffect(
    () =>
      watchSession((now, ended) => {
        setSignedIn(now);
        if (now) return;
        setHandler(undefined);
        setError(undefined);
        if (ended) setNotice(SESSION_ENDED);
      }),
    [],
  );

  useEffect(() => {
    if (!signedIn) return;
    let active = true;
    api.getSignedInHandler().then(
      (found) => {
        if (!active) return;
        setHandler(found);
        setNotice(undefined);
      },
      (reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) return;
        if (reason instanceof ApiError && reason.status === 403) {
          setNotice(reason.message);
          void signOut();
          return;
        }
        setError(
          reason instanceof Error ? reason : new Error("The request failed"),
        );
      },
    );
    return () => {
      active = false;
    };
  }, [signedIn]);

  const session = useMemo<Session>(
    () => ({
      signedIn,
      handler,
      notice,
      error,
      signOut: () => {
        setNotice(undefined);
        void signOut();
      },
    }),
    [signedIn, handler, notice, error],
  );

  return <SessionContext value={session}>{children}</SessionContext>;
}
