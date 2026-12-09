import { describe, expect, test } from "vitest";
import {
  mapFieldErrors,
  parseIntervals,
  sameForm,
  toForm,
  toRequest,
  type SettingsOut,
} from "../../src/pages/settings/settingsForm";

const saved: SettingsOut = {
  exam_date: "2027-05-02",
  papers: [1, 2, 3, 4, 5, 6],
  study_weekdays: [0, 1, 2, 3, 4, 5],
  hours_per_week: "20",
  minutes_per_topic: 45,
  daily_pages: null,
  revision_intervals: [3, 7, 21, 60],
  show_outdated: false,
};

describe("settings form mapping", () => {
  test("the API's values fill the form", () => {
    expect(toForm(saved)).toEqual({
      examDate: "2027-05-02",
      papers: ["1", "2", "3", "4", "5", "6"],
      weekdays: ["0", "1", "2", "3", "4", "5"],
      hours: "20",
      minutes: "45",
      dailyPages: "",
      intervals: "3, 7, 21, 60",
      showOutdated: false,
    });
  });

  test("the form round-trips to the same request", () => {
    const request = toRequest(toForm(saved));
    expect(request).toEqual(saved);
  });

  test("empty daily pages and exam date become null; hours stay a string", () => {
    const form = { ...toForm(saved), examDate: "", dailyPages: " ", hours: " 12.5 " };
    expect(toRequest(form)).toMatchObject({
      exam_date: null,
      daily_pages: null,
      hours_per_week: "12.5",
    });
  });

  test("intervals accept commas and spaces; junk is NaN for the server to refuse", () => {
    expect(parseIntervals("3, 7 21,60")).toEqual([3, 7, 21, 60]);
    expect(parseIntervals("")).toEqual([]);
    expect(parseIntervals("3, x")[1]).toBeNaN();
  });

  test("sameForm detects edits", () => {
    expect(sameForm(toForm(saved), toForm(saved))).toBe(true);
    expect(sameForm(toForm(saved), { ...toForm(saved), hours: "21" })).toBe(false);
  });
});

describe("mapFieldErrors", () => {
  test("puts each key on its field", () => {
    expect(mapFieldErrors({ hours_per_week: "must be greater than 0" })).toEqual({
      fields: { hours: "must be greater than 0" },
      form: [],
    });
  });

  test("an interval index names the interval", () => {
    expect(mapFieldErrors({ "revision_intervals.1": "must be positive" }).fields.intervals).toBe(
      "Interval 2: must be positive",
    );
  });

  test("the body key and unknown keys are form-level", () => {
    expect(mapFieldErrors({ "": "papers must be non-empty", mystery: "odd" })).toEqual({
      fields: {},
      form: ["papers must be non-empty", "mystery: odd"],
    });
  });
});
