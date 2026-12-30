import { type SyntheticEvent, useState } from "react";
import { type AllowedModel, api, type Settings } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { PageHeader } from "../components/PageHeader";
import { ResetPanel } from "../components/ResetPanel";
import { StatePanel } from "../components/StatePanel";
import { time } from "../format";
import { useHandler } from "../sessionContext";
import {
  changes,
  fromForm,
  limitFields,
  noiseFields,
  objectiveFields,
  type SettingField,
  type SettingsForm,
  toForm,
  toleranceFields,
} from "../settingsForm";
import { chooseTheme, savedTheme, type Theme } from "../theme";
import { useLoad } from "../useLoad";

const groups: [string, string, SettingField[]][] = [
  ["Limits", "What a payout and a round may come to.", limitFields],
  [
    "Business objectives",
    "A new version must reach these on the held-out set.",
    objectiveFields,
  ],
  [
    "Noise",
    "A measure counts as better only when it improves by more than this.",
    noiseFields,
  ],
  [
    "Tolerance",
    "A new version is rolled back if a measure gets worse by more than this.",
    toleranceFields,
  ],
];

const themes: [Theme, string][] = [
  ["light", "Light"],
  ["dark", "Dark"],
  ["system", "Same as this computer"],
];

export function SettingsPage() {
  const { data: settings, error, reload } = useLoad(api.getSettings);
  const { data: models } = useLoad(api.listModels);

  return (
    <>
      <PageHeader
        title="Settings"
        lead="The limits the improver works to and can't change. Every handler can read them, and a handler who can sign off payouts over the limit can change them."
      />
      <div className="stack">
        {settings ? (
          <SettingsEditor
            key={`${settings.changed_at}-${settings.changed_by ?? ""}`}
            settings={settings}
            onSaved={reload}
          />
        ) : (
          <section className="panel">
            <StatePanel error={error} />
          </section>
        )}
        <ModelsPanel models={models} />
        <AppearancePanel />
        <ResetPanel onReset={reload} />
      </div>
    </>
  );
}

function savedLine(settings: Settings): string {
  if (settings.changed_by === null) return "These are the starting values.";
  return `Last changed by ${settings.changed_by} at ${time(settings.changed_at)}.`;
}

function SettingsEditor({
  settings,
  onSaved,
}: Readonly<{ settings: Settings; onSaved: () => void }>) {
  const handler = useHandler();
  const [saved] = useState(() => toForm(settings));
  const [form, setForm] = useState<SettingsForm>(saved);
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();
  const canChange = handler.can_approve_over_limit;
  const changed = changes(saved, form);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(undefined);
    setConfirming(true);
  }

  function save() {
    setSending(true);
    api.updateSettings(fromForm(form)).then(onSaved, (reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Saving failed");
      setSending(false);
    });
  }

  return (
    <form className="stack" onSubmit={submit} aria-label="Settings">
      {!canChange && (
        <p className="note">
          {handler.name} can see these settings but can't change them. Only a
          handler who can sign off payouts over the limit can.
        </p>
      )}
      <div className="settings-grid">
        {groups.map(([title, about, fields]) => (
          <fieldset className="panel settings-group" key={title}>
            <legend>{title}</legend>
            <p className="muted small">{about}</p>
            {fields.map((field) => (
              <SettingInput
                key={field.key}
                field={field}
                value={form[field.key]}
                disabled={!canChange}
                onChange={(value) => {
                  setForm({ ...form, [field.key]: value });
                }}
              />
            ))}
          </fieldset>
        ))}
      </div>
      <div className="form-footer">
        <p className="small muted">{savedLine(settings)}</p>
        {canChange && (
          <button
            type="submit"
            className="button"
            disabled={changed.length === 0}
          >
            Save changes
          </button>
        )}
      </div>
      {confirming && (
        <ConfirmDialog
          title="Save these settings?"
          confirm="Save settings"
          sending={sending}
          error={error}
          onConfirm={save}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>A new round and the next decisions will use them.</p>
          <ul>
            {changed.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </ConfirmDialog>
      )}
    </form>
  );
}

function SettingInput({
  field,
  value,
  disabled,
  onChange,
}: Readonly<{
  field: SettingField;
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
}>) {
  return (
    <label className="setting">
      <span>
        {field.label}
        {field.prefix && (
          <span className="visually-hidden"> in US dollars</span>
        )}
      </span>
      <span className="setting-value">
        <span className="small muted" aria-hidden="true">
          {field.prefix}
        </span>
        <input
          type="number"
          required
          min={field.min}
          max={field.max}
          step={field.step}
          value={value}
          disabled={disabled}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        <span className="small muted unit">{field.unit}</span>
      </span>
    </label>
  );
}

function ModelsPanel({ models }: Readonly<{ models?: AllowedModel[] }>) {
  return (
    <section className="panel stack" aria-labelledby="models-title">
      <h2 id="models-title">Models allowed</h2>
      <p className="muted small">
        Set in a file by the team, so they can't be changed here.
      </p>
      {!models && <StatePanel />}
      {models && (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Reasoning efforts</th>
                <th className="num">Input, $ per million tokens</th>
                <th className="num">Output, $ per million tokens</th>
              </tr>
            </thead>
            <tbody>
              {models.map((model) => (
                <tr key={model.model}>
                  <td className="mono">{model.model}</td>
                  <td>{model.reasoning_efforts.join(", ")}</td>
                  <td className="num mono">${model.input_price.toFixed(2)}</td>
                  <td className="num mono">${model.output_price.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AppearancePanel() {
  const [theme, setTheme] = useState<Theme>(savedTheme);
  return (
    <fieldset className="panel settings-group">
      <legend>Appearance</legend>
      <p className="muted small">This browser remembers your choice.</p>
      <div className="choices">
        {themes.map(([value, name]) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name="theme"
              value={value}
              checked={theme === value}
              onChange={() => {
                chooseTheme(value);
                setTheme(value);
              }}
            />
            {name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
