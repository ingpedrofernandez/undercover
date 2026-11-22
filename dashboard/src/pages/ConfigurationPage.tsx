import { useCallback, useState } from "react";
import { api, type ConfigurationVersion, type VersionSummary } from "../api";
import { VersionChip } from "../components/Chips";
import { DiffView } from "../components/DiffView";
import { PageHeader } from "../components/PageHeader";
import { StatePanel } from "../components/StatePanel";
import { time } from "../format";
import { REFRESH_MS, useLoad } from "../useLoad";

export function ConfigurationPage() {
  const { data: versions, error } = useLoad(api.listVersions, REFRESH_MS);
  const [chosen, setChosen] = useState<number>();
  const current = versions?.find((version) => version.current);
  const selected = chosen ?? current?.version;

  return (
    <>
      <PageHeader
        title="Configuration"
        lead="The claim agent's instructions, model and reasoning effort, kept in versions. A new version comes only from an approved proposal on the Improvement page, so this page is read only."
      />
      {!versions && (
        <section className="panel">
          <StatePanel error={error} />
        </section>
      )}
      {current && <CurrentVersion version={current.version} />}
      {versions && (
        <VersionsTable
          versions={versions}
          selected={selected}
          onSelect={setChosen}
        />
      )}
      {selected !== undefined && <VersionDetails version={selected} />}
    </>
  );
}

function useVersion(version: number) {
  const load = useCallback(() => api.getVersion(version), [version]);
  return useLoad(load);
}

function CurrentVersion({ version }: Readonly<{ version: number }>) {
  const { data, error } = useVersion(version);
  return (
    <section className="panel stack" aria-labelledby="current-title">
      <h2 id="current-title">Current version</h2>
      {!data && <StatePanel error={error} />}
      {data && (
        <>
          <dl className="facts">
            <div>
              <dt>Version</dt>
              <dd className="mono">{data.version}</dd>
            </div>
            <div>
              <dt>Model</dt>
              <dd className="mono">{data.model}</dd>
            </div>
            <div>
              <dt>Reasoning effort</dt>
              <dd>{data.reasoning_effort}</dd>
            </div>
          </dl>
          <pre className="instructions scroll-box">{data.instructions}</pre>
        </>
      )}
    </section>
  );
}

function VersionsTable({
  versions,
  selected,
  onSelect,
}: Readonly<{
  versions: VersionSummary[];
  selected?: number;
  onSelect: (version: number) => void;
}>) {
  return (
    <section className="panel stack" aria-labelledby="versions-title">
      <h2 id="versions-title">Every version</h2>
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>Version</th>
              <th>State</th>
              <th>Model</th>
              <th>Effort</th>
              <th>Approved by</th>
              <th>Approved</th>
              <th>Reason</th>
            </tr>
          </thead>
          <tbody>
            {versions.map((version) => (
              <tr
                key={version.version}
                aria-current={version.version === selected ? "true" : undefined}
                className={version.version === selected ? "selected" : ""}
              >
                <td className="nowrap">
                  <button
                    type="button"
                    className="link-button mono"
                    onClick={() => {
                      onSelect(version.version);
                    }}
                  >
                    Version {version.version}
                  </button>
                  {version.current && (
                    <span className="small muted"> current</span>
                  )}
                </td>
                <td>
                  <VersionChip status={version.status} />
                </td>
                <td className="mono nowrap">{version.model}</td>
                <td>{version.reasoning_effort}</td>
                <td className="nowrap">{version.approved_by}</td>
                <td className="nowrap mono">{time(version.approved_at)}</td>
                <td className="small">{version.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function VersionDetails({ version }: Readonly<{ version: number }>) {
  const { data, error } = useVersion(version);
  return (
    <section className="panel stack" aria-labelledby="details-title">
      <h2 id="details-title">Version {version}</h2>
      {!data && <StatePanel error={error} />}
      {data && <Details version={data} />}
    </section>
  );
}

function Details({ version }: Readonly<{ version: ConfigurationVersion }>) {
  const before =
    version.model_before === null
      ? "First version"
      : `${version.model_before} (${version.reasoning_effort_before ?? ""})`;
  return (
    <>
      <p>{version.reason}</p>
      <dl className="facts">
        <div>
          <dt>Proposed by</dt>
          <dd>{version.proposed_by}</dd>
        </div>
        <div>
          <dt>Approved by</dt>
          <dd>{version.approved_by}</dd>
        </div>
        <div>
          <dt>Approved</dt>
          <dd>{time(version.approved_at)}</dd>
        </div>
        <div>
          <dt>Model and effort before</dt>
          <dd className="mono">{before}</dd>
        </div>
        <div>
          <dt>Model and effort</dt>
          <dd className="mono">
            {version.model} ({version.reasoning_effort})
          </dd>
        </div>
      </dl>
      <DiffView
        lines={version.diff}
        label={`What version ${String(version.version)} changed`}
      />
    </>
  );
}
