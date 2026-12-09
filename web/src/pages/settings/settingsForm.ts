/** Settings form state <-> the API's StudySettings (pure, unit-tested). */
import type { Schemas } from "../../api/client";

export type SettingsIn = Schemas["StudySettings-Input"];
export type SettingsOut = Schemas["StudySettings-Output"];

export type SettingsForm = {
  examDate: string;
  papers: string[];
  weekdays: string[];
  hours: string;
  minutes: string;
  dailyPages: string;
  intervals: string;
  showOutdated: boolean;
};

export type FormField = keyof SettingsForm;

/** Request-body field name per form field; `ApiProblem.fieldErrors()` keys start with these. */
export const API_FIELD: Record<FormField, string> = {
  examDate: "exam_date",
  papers: "papers",
  weekdays: "study_weekdays",
  hours: "hours_per_week",
  minutes: "minutes_per_topic",
  dailyPages: "daily_pages",
  intervals: "revision_intervals",
  showOutdated: "show_outdated",
};

export function toForm(settings: SettingsOut): SettingsForm {
  return {
    examDate: settings.exam_date ?? "",
    papers: settings.papers.map(String),
    weekdays: settings.study_weekdays.map(String),
    hours: String(settings.hours_per_week),
    minutes: String(settings.minutes_per_topic),
    dailyPages: settings.daily_pages === null ? "" : String(settings.daily_pages),
    intervals: settings.revision_intervals.join(", "),
    showOutdated: settings.show_outdated,
  };
}

/** `"3, 7 21"` becomes `[3, 7, 21]`; anything that is not a number is sent as NaN (null) so the server refuses it. */
export function parseIntervals(text: string): number[] {
  return text
    .split(/[\s,]+/)
    .filter((part) => part !== "")
    .map(Number);
}

export function toRequest(form: SettingsForm): SettingsIn {
  const dailyPages = form.dailyPages.trim();
  return {
    exam_date: form.examDate === "" ? null : form.examDate,
    papers: form.papers.map(Number),
    study_weekdays: form.weekdays.map(Number),
    hours_per_week: form.hours.trim(),
    minutes_per_topic: Number(form.minutes),
    daily_pages: dailyPages === "" ? null : Number(dailyPages),
    revision_intervals: parseIntervals(form.intervals),
    show_outdated: form.showOutdated,
  };
}

export function sameForm(a: SettingsForm, b: SettingsForm): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export type MappedErrors = { fields: Partial<Record<FormField, string>>; form: string[] };

/**
 * Sort `ApiProblem.fieldErrors()` onto form fields. `revision_intervals.2` becomes
 * "Interval 3: ..." on the intervals field; `""` and unknown keys are form-level.
 */
export function mapFieldErrors(errors: Record<string, string>): MappedErrors {
  const fields: Partial<Record<FormField, string>> = {};
  const form: string[] = [];
  const byApi = new Map(
    (Object.entries(API_FIELD) as [FormField, string][]).map(([field, api]) => [api, field]),
  );
  for (const [key, message] of Object.entries(errors)) {
    const [head = "", index] = key.split(".");
    const field = byApi.get(head);
    if (field === undefined) {
      form.push(key === "" ? message : `${key}: ${message}`);
      continue;
    }
    const text =
      field === "intervals" && index !== undefined && /^\d+$/.test(index)
        ? `Interval ${Number(index) + 1}: ${message}`
        : message;
    fields[field] = fields[field] === undefined ? text : `${fields[field]}. ${text}`;
  }
  return { fields, form };
}
