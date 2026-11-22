import type { Round, RoundStage } from "../api";

const STEPS: [RoundStage, string][] = [
  ["first_evaluations", "First evaluations"],
  ["improving", "Improver working"],
  ["waiting_for_change", "Change waiting for approval"],
  ["evaluating", "Evaluations"],
  ["verdict", "Verdict"],
  ["waiting_for_recipe", "Recipe waiting for approval"],
  ["finished", "Finished"],
];

const COUNTED: RoundStage[] = ["first_evaluations", "evaluating"];
const EVALUATIONS = 3;

function stepLabel(stage: RoundStage, name: string, round: Round): string {
  if (stage !== round.stage || !COUNTED.includes(stage)) return name;
  const number = Math.min(round.evaluations_done + 1, EVALUATIONS);
  return `${name} (${String(number)} of ${String(EVALUATIONS)})`;
}

function DoneMark() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12">
      <path
        d="M2 6.5 5 9.5 10 3"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
      />
    </svg>
  );
}

// Where a round has got to, in words, with the current stage marked.
export function RoundProgress({ round }: Readonly<{ round: Round }>) {
  const stopped = round.stage === "stopped";
  const current = STEPS.findIndex(([stage]) => stage === round.stage);
  const steps: [RoundStage, string][] = stopped
    ? [...STEPS.slice(0, -1), ["stopped", "Stopped"]]
    : STEPS;

  function state(index: number): string {
    if (stopped) return index === steps.length - 1 ? "current" : "todo";
    if (index < current) return "done";
    return index === current ? "current" : "todo";
  }

  return (
    <ol className="progress" aria-label="Where this round has got to">
      {steps.map(([stage, name], index) => {
        const stepState = state(index);
        return (
          <li
            key={stage}
            className={`progress-step step-${stepState}`}
            aria-current={stepState === "current" ? "step" : undefined}
          >
            <span className="progress-mark" aria-hidden="true">
              {stepState === "done" ? <DoneMark /> : index + 1}
            </span>
            <span>{stepLabel(stage, name, round)}</span>
          </li>
        );
      })}
    </ol>
  );
}
