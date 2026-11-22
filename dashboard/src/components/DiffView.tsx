import type { DiffKind, DiffLine } from "../api";

const marks: Record<DiffKind, string> = {
  added: "+",
  removed: "-",
  unchanged: " ",
};

const spoken: Record<DiffKind, string> = {
  added: "Added: ",
  removed: "Removed: ",
  unchanged: "",
};

function changedLine(changed: number): string {
  if (changed === 0) return "No lines changed.";
  return `${String(changed)} ${changed === 1 ? "line" : "lines"} changed.`;
}

// One diff view for versions and recipes: a change shows by sign as well as color.
export function DiffView({
  lines,
  label,
}: Readonly<{ lines: DiffLine[]; label: string }>) {
  const changed = lines.filter((line) => line.kind !== "unchanged").length;
  return (
    <figure className="diff-frame">
      <figcaption className="small muted">{changedLine(changed)}</figcaption>
      <ol className="diff" aria-label={label}>
        {lines.map((line, index) => (
          <li
            key={`${String(index)}-${line.kind}`}
            className={`diff-${line.kind}`}
          >
            <span className="diff-mark" aria-hidden="true">
              {marks[line.kind]}
            </span>
            <span className="visually-hidden">{spoken[line.kind]}</span>
            <span className="diff-text">{line.text || " "}</span>
          </li>
        ))}
      </ol>
    </figure>
  );
}
