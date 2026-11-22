import { useId } from "react";
import type { VersionSummary } from "../api";
import { gradeScore, percent, versionLabels } from "../format";

const WIDTH = 1120;
const LEFT = 64;
const RIGHT = 92;
const PANEL_HEIGHT = 118;
const PANEL_GAP = 34;
const TOP = 22;
const BOTTOM = 26;
const HEIGHT = TOP + 2 * PANEL_HEIGHT + PANEL_GAP + BOTTOM;

interface Measure {
  title: string;
  max: number;
  floor: number;
  label: (value: number) => string;
  value: (version: VersionSummary) => number | null;
}

function xOf(index: number, count: number): number {
  const span = WIDTH - LEFT - RIGHT;
  return count === 1
    ? LEFT + span / 2
    : LEFT + 24 + ((span - 48) * index) / (count - 1);
}

function Mark({
  version,
  x,
  y,
  text,
}: Readonly<{ version: VersionSummary; x: number; y: number; text: string }>) {
  const kept = version.status === "kept";
  return (
    <g className="chart-mark">
      <title>
        {`Version ${String(version.version)}, ${versionLabels[version.status]}: ${text}`}
      </title>
      <circle cx={x} cy={y} r={12} fill="transparent" />
      {kept ? (
        <circle cx={x} cy={y} r={5} className="mark-kept" />
      ) : (
        <path
          d={`M ${String(x)} ${String(y - 6)} L ${String(x + 6)} ${String(y)} L ${String(x)} ${String(y + 6)} L ${String(x - 6)} ${String(y)} Z`}
          className="mark-rolled-back"
        />
      )}
    </g>
  );
}

function Panel({
  measure,
  versions,
  top,
}: Readonly<{ measure: Measure; versions: VersionSummary[]; top: number }>) {
  const yOf = (value: number) =>
    top + PANEL_HEIGHT - (value / measure.max) * PANEL_HEIGHT;
  const ticks = [0, measure.max / 2, measure.max];
  return (
    <g>
      <text x={LEFT} y={top - 8} className="chart-title">
        {measure.title}
      </text>
      {ticks.map((tick) => (
        <g key={tick}>
          <line
            x1={LEFT}
            x2={WIDTH - RIGHT}
            y1={yOf(tick)}
            y2={yOf(tick)}
            className="chart-grid"
          />
          <text x={LEFT - 8} y={yOf(tick) + 4} className="chart-tick">
            {measure.label(tick)}
          </text>
        </g>
      ))}
      <line
        x1={LEFT}
        x2={WIDTH - RIGHT}
        y1={yOf(measure.floor)}
        y2={yOf(measure.floor)}
        className="chart-floor"
      />
      <text
        x={WIDTH - RIGHT + 8}
        y={yOf(measure.floor) + 4}
        className="chart-floor-label"
      >
        Floor {measure.label(measure.floor)}
      </text>
      {versions.map((version, index) => {
        const value = measure.value(version);
        const x = xOf(index, versions.length);
        if (value === null)
          return (
            <text
              key={version.version}
              x={x}
              y={top + PANEL_HEIGHT - 6}
              className="chart-none"
            >
              No grade
            </text>
          );
        return (
          <Mark
            key={version.version}
            version={version}
            x={x}
            y={yOf(value)}
            text={`${measure.title} ${measure.label(value)}`}
          />
        );
      })}
    </g>
  );
}

function describe(version: VersionSummary): string {
  const scores = version.held_out;
  if (!scores) return "";
  return `Version ${String(version.version)}, ${versionLabels[version.status]}: accuracy ${percent(scores.accuracy)}, grade ${gradeScore(scores.grade)}.`;
}

// Held-out accuracy and grade for each version tried, in two panels on one
// version axis because their scales differ. Shape as well as color marks the verdict.
export function ScoresChart({
  versions,
  floors,
}: Readonly<{
  versions: VersionSummary[];
  floors: { accuracy: number; grade: number };
}>) {
  const id = useId();
  const shown = versions
    .filter(
      (version) =>
        version.held_out !== null &&
        (version.status === "kept" || version.status === "rolled_back"),
    )
    .sort((a, b) => a.version - b.version);

  if (shown.length === 0)
    return (
      <p className="muted">
        No version has held-out scores yet. They appear after a round's
        evaluations.
      </p>
    );

  const measures: Measure[] = [
    {
      title: "Accuracy",
      max: 1,
      floor: floors.accuracy,
      label: percent,
      value: (version) => version.held_out?.accuracy ?? null,
    },
    {
      title: "Grade",
      max: 3,
      floor: floors.grade,
      label: (value) => value.toFixed(1),
      value: (version) => version.held_out?.grade ?? null,
    },
  ];

  return (
    <figure className="chart">
      <div className="chart-legend">
        <span>
          <svg width="14" height="14" aria-hidden="true">
            <circle cx="7" cy="7" r="5" className="mark-kept" />
          </svg>
          Kept
        </span>
        <span>
          <svg width="14" height="14" aria-hidden="true">
            <path
              d="M 7 1 L 13 7 L 7 13 L 1 7 Z"
              className="mark-rolled-back"
            />
          </svg>
          Rolled back
        </span>
      </div>
      <svg
        viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
        role="img"
        aria-labelledby={`${id}-title ${id}-desc`}
      >
        <title id={`${id}-title`}>
          Held-out accuracy and grade of each version tried
        </title>
        <desc id={`${id}-desc`}>{shown.map(describe).join(" ")}</desc>
        <Panel measure={measures[0]} versions={shown} top={TOP} />
        <Panel
          measure={measures[1]}
          versions={shown}
          top={TOP + PANEL_HEIGHT + PANEL_GAP}
        />
        {shown.map((version, index) => (
          <text
            key={version.version}
            x={xOf(index, shown.length)}
            y={HEIGHT - 8}
            className="chart-version"
          >
            v{version.version}
          </text>
        ))}
      </svg>
    </figure>
  );
}
