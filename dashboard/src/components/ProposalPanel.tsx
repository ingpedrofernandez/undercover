import { useState } from "react";
import { api, type DecisionOnProposal, type Proposal } from "../api";
import { useHandler } from "../sessionContext";
import { ConfirmDialog } from "./ConfirmDialog";
import { DiffView } from "./DiffView";

function ModelChange({ proposal }: Readonly<{ proposal: Proposal }>) {
  return (
    <dl className="facts">
      <div>
        <dt>Model and effort now</dt>
        <dd className="mono">
          {proposal.model_before} ({proposal.reasoning_effort_before})
        </dd>
      </div>
      <div>
        <dt>Model and effort proposed</dt>
        <dd className="mono">
          {proposal.model} ({proposal.reasoning_effort})
        </dd>
      </div>
    </dl>
  );
}

// A change or a new recipe waiting for a handler, shown as a diff.
export function ProposalPanel({
  proposal,
  onDecided,
}: Readonly<{ proposal: Proposal; onDecided: () => void }>) {
  const handler = useHandler();
  const [asking, setAsking] = useState<DecisionOnProposal>();
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();
  const isChange = proposal.kind === "change";
  const noun = isChange ? "change" : "new recipe";

  function ask(decision: DecisionOnProposal) {
    setError(undefined);
    setAsking(decision);
  }

  function send(decision: DecisionOnProposal) {
    setSending(true);
    const why = decision === "reject" ? reason.trim() : "";
    api
      .decideProposal(proposal.round_id, proposal.proposal_id, decision, why)
      .then(
        () => {
          setAsking(undefined);
          onDecided();
        },
        (refused: unknown) => {
          setError(
            refused instanceof Error ? refused.message : "The decision failed",
          );
        },
      )
      .finally(() => {
        setSending(false);
      });
  }

  return (
    <section className="panel stack" aria-labelledby="proposal-title">
      <h2 id="proposal-title">
        {isChange ? "A change" : "A new recipe"} is waiting for approval
      </h2>
      <p>{proposal.reason}</p>
      {isChange && <ModelChange proposal={proposal} />}
      <DiffView
        lines={proposal.diff}
        label={isChange ? "The proposed instructions" : "The proposed recipe"}
      />
      {handler.can_approve_over_limit ? (
        <div className="page-actions">
          <button
            type="button"
            className="button"
            onClick={() => {
              ask("approve");
            }}
          >
            Approve
          </button>
          <button
            type="button"
            className="button-quiet"
            onClick={() => {
              ask("reject");
            }}
          >
            Reject
          </button>
        </div>
      ) : (
        <p className="note">
          {handler.name} can read this proposal but can't approve or reject it.
          Only a handler who can sign off payouts over the limit can.
        </p>
      )}
      {asking === "approve" && (
        <ConfirmDialog
          title={`Approve this ${noun}?`}
          confirm="Approve"
          sending={sending}
          error={error}
          onConfirm={() => {
            send("approve");
          }}
          onCancel={() => {
            setAsking(undefined);
          }}
        >
          <p>
            {isChange
              ? "The improver will evaluate it. Code then keeps it or rolls it back on the held-out claims."
              : "The next round will follow this recipe."}
          </p>
        </ConfirmDialog>
      )}
      {asking === "reject" && (
        <ConfirmDialog
          title={`Reject this ${noun}?`}
          confirm="Reject"
          sending={sending || !reason.trim()}
          error={error}
          onConfirm={() => {
            send("reject");
          }}
          onCancel={() => {
            setAsking(undefined);
          }}
        >
          <label className="field">
            Your reason, which goes back to the improver
            <textarea
              rows={3}
              required
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
              }}
            />
          </label>
        </ConfirmDialog>
      )}
    </section>
  );
}
