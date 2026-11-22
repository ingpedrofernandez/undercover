import { useState } from "react";
import { api, type Round, type Settings, type VersionSummary } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { PageHeader } from "../components/PageHeader";
import { ProposalPanel } from "../components/ProposalPanel";
import { RecipeVersions } from "../components/RecipeVersions";
import { RoundProgress } from "../components/RoundProgress";
import { RoundsTable } from "../components/RoundsTable";
import { ScoresChart } from "../components/ScoresChart";
import { StatePanel } from "../components/StatePanel";
import { useHandler } from "../sessionContext";
import { REFRESH_MS, useLoad } from "../useLoad";

const isOpen = (round: Round) =>
  round.stage !== "finished" && round.stage !== "stopped";

function RoundAction({
  open,
  onChanged,
}: Readonly<{ open?: Round; onChanged: () => void }>) {
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();
  const stopping = open !== undefined;

  function act() {
    setSending(true);
    const action = open ? api.stopRound(open.round_id) : api.startRound();
    action
      .then(
        () => {
          setConfirming(false);
          onChanged();
        },
        (refused: unknown) => {
          setError(
            refused instanceof Error ? refused.message : "The action failed",
          );
        },
      )
      .finally(() => {
        setSending(false);
      });
  }

  return (
    <>
      <button
        type="button"
        className={stopping ? "button-quiet" : "button"}
        onClick={() => {
          setError(undefined);
          setConfirming(true);
        }}
      >
        {stopping ? "Stop the round" : "Start a round"}
      </button>
      {confirming && (
        <ConfirmDialog
          title={stopping ? "Stop this round?" : "Start a round?"}
          confirm={stopping ? "Stop the round" : "Start the round"}
          sending={sending}
          error={error}
          onConfirm={act}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>
            {stopping
              ? "No more claims or model calls start for it. If it has no verdict yet, the current version stays as it is."
              : "The improver will work to the current settings, and spends model credit up to the round's limit."}
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}

function ChartSection({
  versions,
  settings,
}: Readonly<{ versions?: VersionSummary[]; settings?: Settings }>) {
  return (
    <section className="panel stack" aria-labelledby="chart-title">
      <h2 id="chart-title">Held-out scores by version</h2>
      {versions && settings ? (
        <ScoresChart versions={versions} floors={settings.objectives} />
      ) : (
        <StatePanel />
      )}
    </section>
  );
}

function RoundsSection({
  rounds,
  error,
  canAct,
}: Readonly<{ rounds?: Round[]; error?: Error; canAct: boolean }>) {
  return (
    <section className="panel stack" aria-labelledby="rounds-title">
      <h2 id="rounds-title">Rounds</h2>
      {!rounds && <StatePanel error={error} />}
      {rounds?.length === 0 && (
        <p className="muted">
          No rounds yet.{" "}
          {canAct
            ? "Start a round to have the improver propose a better version."
            : "A senior handler can start the first one."}
        </p>
      )}
      {rounds && rounds.length > 0 && <RoundsTable rounds={rounds} />}
    </section>
  );
}

export function ImprovementPage() {
  const handler = useHandler();
  const { data: rounds, error, reload } = useLoad(api.listRounds, REFRESH_MS);
  const { data: versions } = useLoad(api.listVersions, REFRESH_MS);
  const { data: recipes } = useLoad(api.listRecipes, REFRESH_MS);
  const { data: settings } = useLoad(api.getSettings);
  const open = rounds?.find(isOpen);
  const waiting = open?.proposals.find((p) => p.status === "waiting");
  const canAct = handler.can_approve_over_limit;

  return (
    <>
      <PageHeader
        title="Improvement"
        lead="A round has the improver propose a better version of the claim agent. A handler approves each proposal, and code keeps or rolls back the version on the held-out claims."
      >
        {canAct && rounds && <RoundAction open={open} onChanged={reload} />}
      </PageHeader>
      <div className="stack">
        {!canAct && (
          <p className="note">
            {handler.name} can follow the rounds but can't start or stop them or
            decide a proposal. Only a handler who can sign off payouts over the
            limit can.
          </p>
        )}
        {open && (
          <section className="panel stack" aria-labelledby="open-title">
            <h2 id="open-title">Round {open.round_id}</h2>
            <RoundProgress round={open} />
          </section>
        )}
        {waiting && (
          <ProposalPanel
            key={waiting.proposal_id}
            proposal={waiting}
            onDecided={reload}
          />
        )}
        <ChartSection versions={versions} settings={settings} />
        <RoundsSection rounds={rounds} error={error} canAct={canAct} />
        <section className="panel stack" aria-labelledby="recipes-title">
          <h2 id="recipes-title">Recipe versions</h2>
          {recipes ? <RecipeVersions recipes={recipes} /> : <StatePanel />}
        </section>
      </div>
    </>
  );
}
