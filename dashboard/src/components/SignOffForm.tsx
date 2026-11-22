import { type SyntheticEvent, useState } from "react";
import { api } from "../api";
import { useHandler } from "../sessionContext";

export function SignOffForm({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const handler = useHandler();
  const [error, setError] = useState<string>();
  const [sending, setSending] = useState(false);

  if (!handler.can_approve_over_limit)
    return (
      <p className="form-note muted">
        {handler.name} can't sign off payouts over the approval limit. A senior
        handler needs to sign off this one.
      </p>
    );

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    api.signOff(claimId).then(onSignedOff, (reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Sign-off failed");
      setSending(false);
    });
  }

  return (
    <form className="sign-off-form" onSubmit={submit}>
      <span className="small muted">Signing off as {handler.name}</span>
      <button type="submit" className="button" disabled={sending}>
        Sign off
      </button>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
