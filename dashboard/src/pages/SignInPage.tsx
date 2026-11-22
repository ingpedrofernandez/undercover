import { type SyntheticEvent, useState } from "react";
import { Navigate, useLocation } from "react-router";
import { signIn } from "../auth";
import { Message } from "../components/Message";
import { useSession } from "../sessionContext";

export function SignInPage() {
  const { signedIn, notice } = useSession();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [sending, setSending] = useState(false);

  if (signedIn === undefined) return <Message />;
  if (signedIn) {
    const asked = location.state as { from?: string } | null;
    return <Navigate to={asked?.from ?? "/"} replace />;
  }

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    setError(undefined);
    signIn(email, password).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Sign-in failed");
      setSending(false);
    });
  }

  const shown = error ?? notice;
  return (
    <main className="sign-in">
      <form className="panel sign-in-form" onSubmit={submit}>
        <p className="brand">
          UnderCover <span className="tagline">claims</span>
        </p>
        <h1>Sign in</h1>
        <p className="muted">Use your UnderCover handler account.</p>
        <label>
          Email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
        </label>
        <button type="submit" className="button" disabled={sending}>
          {sending ? "Signing in..." : "Sign in"}
        </button>
        {shown && (
          <p className="form-error" role="alert">
            {shown}
          </p>
        )}
      </form>
    </main>
  );
}
