import type { Proposal, Round, Scores } from "../api";
import { cost, gradeScore, percent, roundStageLabels, time } from "../format";
import { VersionChip } from "./Chips";

function beforeAfter(
  before: Scores | null,
  after: Scores | null,
  show: (scores: Scores) => string,
): string {
  if (!before) return "None";
  return after ? `${show(before)} to ${show(after)}` : show(before);
}

function stageClass(round: Round): string {
  if (round.stage === "finished") return "run-finished";
  return round.stage === "stopped" ? "run-stopped" : "run-running";
}

function outcome(round: Round): string {
  if (round.why) return round.why;
  if (round.stage === "stopped") return "Stopped before its verdict";
  if (round.stage === "finished") return "No version tried";
  return "In progress";
}

function decisionLine(proposal: Proposal): string {
  const what = proposal.kind === "change" ? "Change" : "Recipe";
  if (!proposal.decided_by) return `${what} ${proposal.status}`;
  const at = proposal.decided_at ? ` at ${time(proposal.decided_at)}` : "";
  const why = proposal.rejection ? `: ${proposal.rejection}` : "";
  return `${what} ${proposal.status} by ${proposal.decided_by}${at}${why}`;
}

export function RoundsTable({ rounds }: Readonly<{ rounds: Round[] }>) {
  return (
    <div className="table-scroll">
      <table className="table">
        <thead>
          <tr>
            <th>Round</th>
            <th>Started</th>
            <th>State</th>
            <th className="num">Recipe</th>
            <th className="num">Version tried</th>
            <th className="num">Held-out accuracy</th>
            <th className="num">Held-out grade</th>
            <th>Verdict</th>
            <th>Decisions</th>
            <th className="num">Cost</th>
          </tr>
        </thead>
        <tbody>
          {rounds.map((round) => (
            <tr key={round.round_id}>
              <td className="mono">{round.round_id}</td>
              <td className="nowrap">
                {round.started_by}
                <br />
                <span className="small muted mono">
                  {time(round.started_at)}
                </span>
              </td>
              <td>
                <span className={`chip chip-wrap ${stageClass(round)}`}>
                  {roundStageLabels[round.stage]}
                </span>
              </td>
              <td className="num mono">v{round.recipe_version}</td>
              <td className="num mono">
                {round.tried_version === null
                  ? "None"
                  : `v${String(round.tried_version)}`}
              </td>
              <td className="num mono">
                {beforeAfter(round.scores_before, round.scores_after, (s) =>
                  percent(s.accuracy),
                )}
              </td>
              <td className="num mono">
                {beforeAfter(round.scores_before, round.scores_after, (s) =>
                  gradeScore(s.grade),
                )}
              </td>
              <td>
                {round.verdict && <VersionChip status={round.verdict} />}
                <p className="small">{outcome(round)}</p>
              </td>
              <td className="small">
                {round.proposals.length === 0
                  ? "None"
                  : round.proposals.map((proposal) => (
                      <p key={proposal.proposal_id}>{decisionLine(proposal)}</p>
                    ))}
              </td>
              <td className="num mono">{cost(round.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
