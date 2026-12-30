import { useState } from "react";
import { api, type SeedCounts } from "../api";
import { useHandler } from "../sessionContext";
import { ConfirmDialog } from "./ConfirmDialog";

// Rebuilds every record from UnderCover's data files, as npm run seed does.
export function ResetPanel({ onReset }: Readonly<{ onReset: () => void }>) {
  const handler = useHandler();
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();
  const [counts, setCounts] = useState<SeedCounts>();

  function reset() {
    setSending(true);
    api.reseed().then(
      (found) => {
        setCounts(found);
        setConfirming(false);
        setSending(false);
        onReset();
      },
      (reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Resetting failed");
        setSending(false);
      },
    );
  }

  return (
    <section className="panel stack" aria-labelledby="reset-title">
      <h2 id="reset-title">Reset the data</h2>
      <p className="muted small">
        Puts every claim back in the queue, empties the scoreboard and the
        rounds, and takes the settings, the configuration and the recipe back to
        their first versions.
      </p>
      {handler.can_approve_over_limit ? (
        <div className="form-footer">
          <p className="small muted" role="status">
            {counts &&
              `The data was reset. ${String(counts.claims)} claims are back in the queue.`}
          </p>
          <button
            type="button"
            className="button"
            onClick={() => {
              setError(undefined);
              setConfirming(true);
            }}
          >
            Reset the data
          </button>
        </div>
      ) : (
        <p className="note">
          {handler.name} can't reset the data. Only a handler who can sign off
          payouts over the limit can.
        </p>
      )}
      {confirming && (
        <ConfirmDialog
          title="Reset all the data?"
          confirm="Reset the data"
          sending={sending}
          error={error}
          onConfirm={reset}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>
            Every decision, payment, evaluation and round is deleted. This
            can&apos;t be undone.
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}
