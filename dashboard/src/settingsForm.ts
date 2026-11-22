import type { Margins, SettingsValues } from "./api";
import { money } from "./format";

export interface SettingField {
  key: string;
  label: string;
  unit: string;
  prefix?: string;
  scale: number;
  min: number;
  max?: number;
  step: string;
}

export type SettingsForm = Record<string, string>;

const margin = (group: "noise" | "tolerance", name: string): SettingField[] => [
  {
    key: `${group}.accuracy`,
    label: `${name} on accuracy`,
    unit: "points",
    scale: 100,
    min: 0,
    max: 100,
    step: "0.1",
  },
  {
    key: `${group}.grade`,
    label: `${name} on the grade`,
    unit: "of 3",
    scale: 1,
    min: 0,
    max: 3,
    step: "0.01",
  },
  {
    key: `${group}.cost_per_claim`,
    label: `${name} on cost per claim`,
    unit: "% of old",
    scale: 100,
    min: 0,
    step: "1",
  },
  {
    key: `${group}.seconds_per_claim`,
    label: `${name} on time per claim`,
    unit: "% of old",
    scale: 100,
    min: 0,
    step: "1",
  },
];

export const limitFields: SettingField[] = [
  {
    key: "approval_limit",
    label: "Approval limit",
    unit: "",
    prefix: "$",
    scale: 1,
    min: 0,
    step: "0.01",
  },
  {
    key: "round_spending_limit",
    label: "Spending limit per round",
    unit: "",
    prefix: "$",
    scale: 1,
    min: 0.01,
    step: "0.01",
  },
  {
    key: "round_agents",
    label: "Claim agents at once in a round",
    unit: "agents",
    scale: 1,
    min: 1,
    max: 25,
    step: "1",
  },
];

export const objectiveFields: SettingField[] = [
  {
    key: "objectives.accuracy",
    label: "Floor on held-out accuracy",
    unit: "%",
    scale: 100,
    min: 0,
    max: 100,
    step: "1",
  },
  {
    key: "objectives.grade",
    label: "Floor on the judge's grade",
    unit: "of 3",
    scale: 1,
    min: 0,
    max: 3,
    step: "0.01",
  },
];

export const noiseFields = margin("noise", "Noise");
export const toleranceFields = margin("tolerance", "Tolerance");

const allFields = [
  ...limitFields,
  ...objectiveFields,
  ...noiseFields,
  ...toleranceFields,
];

const scaleOf = (key: string) =>
  allFields.find((field) => field.key === key)?.scale ?? 1;

const shown = (key: string, value: number) =>
  String(Math.round(value * scaleOf(key) * 10000) / 10000);

const marginEntries = (group: string, values: Margins): [string, number][] => [
  [`${group}.accuracy`, values.accuracy],
  [`${group}.grade`, values.grade],
  [`${group}.cost_per_claim`, values.cost_per_claim],
  [`${group}.seconds_per_claim`, values.seconds_per_claim],
];

export function toForm(settings: SettingsValues): SettingsForm {
  const entries: [string, number][] = [
    ["approval_limit", settings.approval_limit],
    ["round_spending_limit", settings.round_spending_limit],
    ["round_agents", settings.round_agents],
    ["objectives.accuracy", settings.objectives.accuracy],
    ["objectives.grade", settings.objectives.grade],
    ...marginEntries("noise", settings.noise),
    ...marginEntries("tolerance", settings.tolerance),
  ];
  return Object.fromEntries(
    entries.map(([key, value]) => [key, shown(key, value)]),
  );
}

export function fromForm(form: SettingsForm): SettingsValues {
  const value = (key: string) => Number(form[key]) / scaleOf(key);
  const margins = (group: string): Margins => ({
    accuracy: value(`${group}.accuracy`),
    grade: value(`${group}.grade`),
    cost_per_claim: value(`${group}.cost_per_claim`),
    seconds_per_claim: value(`${group}.seconds_per_claim`),
  });
  return {
    approval_limit: value("approval_limit"),
    objectives: {
      accuracy: value("objectives.accuracy"),
      grade: value("objectives.grade"),
    },
    noise: margins("noise"),
    tolerance: margins("tolerance"),
    round_spending_limit: value("round_spending_limit"),
    round_agents: value("round_agents"),
  };
}

function changeText(field: SettingField, before: string, after: string) {
  if (field.prefix)
    return `${money(Number(before))} to ${money(Number(after))}`;
  return `${before} to ${after} ${field.unit}`;
}

// Each setting the form changes, worded for the confirmation.
export function changes(before: SettingsForm, after: SettingsForm): string[] {
  return allFields
    .filter((field) => Number(before[field.key]) !== Number(after[field.key]))
    .map(
      (field) =>
        `${field.label}: ${changeText(field, before[field.key], after[field.key])}`,
    );
}
