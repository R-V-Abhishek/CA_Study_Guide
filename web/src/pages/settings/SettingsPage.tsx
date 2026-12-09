import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiProblem, api, queryClient, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { applyTheme, readTheme, type ThemeChoice } from "../../lib/theme";
import {
  Button,
  CheckboxField,
  CheckboxGroup,
  Page,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  TextField,
  useToast,
} from "../../ui";
import {
  mapFieldErrors,
  sameForm,
  toForm,
  toRequest,
  type MappedErrors,
  type SettingsForm,
  type SettingsOut,
} from "./settingsForm";

const PAPERS = [1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `Paper ${n}` }));
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label, i) => ({
  value: String(i),
  label,
}));
const THEMES = [
  { value: "system", label: "System" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];
const NO_ERRORS: MappedErrors = { fields: {}, form: [] };

function ThemeControl() {
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  return (
    <SelectField
      label="Theme"
      name="theme"
      value={theme}
      options={THEMES}
      hint="Applies to this browser only."
      onChange={(value) => {
        const choice = value === "light" || value === "dark" ? value : "system";
        setTheme(choice);
        applyTheme(choice);
      }}
    />
  );
}

function SettingsEditor({ saved }: { saved: SettingsOut }) {
  const toast = useToast();
  const [form, setForm] = useState<SettingsForm>(() => toForm(saved));
  const [errors, setErrors] = useState<MappedErrors>(NO_ERRORS);
  const [failure, setFailure] = useState<unknown>(null);
  const set = <K extends keyof SettingsForm>(key: K, value: SettingsForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  const save = useMutation({
    mutationFn: () => unwrap(api.PUT("/api/settings", { body: toRequest(form) })),
    onSuccess: (updated) => {
      queryClient.setQueryData(keys.settings(), updated);
      setForm(toForm(updated));
      setErrors(NO_ERRORS);
      setFailure(null);
      toast.show({ message: "Settings saved" });
    },
    onError: (error) => {
      if (error instanceof ApiProblem && error.status === 422) {
        const mapped = mapFieldErrors(error.fieldErrors());
        setErrors(mapped);
        setFailure(
          mapped.form.length > 0
            ? new ApiProblem({
                status: 422,
                code: error.code,
                title: "Settings not saved",
                detail: mapped.form.join(" "),
              })
            : null,
        );
      } else {
        setErrors(NO_ERRORS);
        setFailure(error);
      }
    },
  });

  const discard = () => {
    setForm(toForm(saved));
    setErrors(NO_ERRORS);
    setFailure(null);
  };
  const fieldError = errors.fields;

  return (
    <form
      noValidate
      className="grid max-w-2xl gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      {failure !== null && <ProblemMessage error={failure} />}
      <Panel title="Study plan">
        <div className="grid gap-4">
          <TextField
            label="Exam date"
            name="exam_date"
            type="date"
            value={form.examDate}
            error={fieldError.examDate}
            onChange={(value) => set("examDate", value)}
          />
          <CheckboxGroup
            label="Papers"
            name="papers"
            options={PAPERS}
            values={form.papers}
            error={fieldError.papers}
            onChange={(values) => set("papers", values)}
          />
          <CheckboxGroup
            label="Study weekdays"
            name="study_weekdays"
            options={WEEKDAYS}
            values={form.weekdays}
            error={fieldError.weekdays}
            onChange={(values) => set("weekdays", values)}
          />
          <p>
            At v1&apos;s 20 hours a week the planner leaves 1,160 concepts unplaced (measured in
            B4). Raise the hours or daily pages until nothing is left over.
          </p>
          <TextField
            label="Hours a week"
            name="hours_per_week"
            type="number"
            step="any"
            inputMode="decimal"
            value={form.hours}
            error={fieldError.hours}
            onChange={(value) => set("hours", value)}
          />
          <TextField
            label="Minutes per topic"
            name="minutes_per_topic"
            type="number"
            inputMode="numeric"
            value={form.minutes}
            error={fieldError.minutes}
            onChange={(value) => set("minutes", value)}
          />
          <TextField
            label="Daily pages"
            name="daily_pages"
            type="number"
            inputMode="numeric"
            hint="Leave empty to derive from hours"
            value={form.dailyPages}
            error={fieldError.dailyPages}
            onChange={(value) => set("dailyPages", value)}
          />
          <TextField
            label="Revision intervals in days"
            name="revision_intervals"
            hint="At least three numbers, separated by commas, for example 3, 7, 21, 60"
            value={form.intervals}
            error={fieldError.intervals}
            onChange={(value) => set("intervals", value)}
          />
          <CheckboxField
            label="Show outdated items in practice"
            name="show_outdated"
            checked={form.showOutdated}
            error={fieldError.showOutdated}
            onChange={(checked) => set("showOutdated", checked)}
          />
        </div>
      </Panel>
      <div className="flex gap-3">
        <Button type="submit" variant="primary" busy={save.isPending}>
          Save settings
        </Button>
        <Button variant="quiet" disabled={sameForm(form, toForm(saved))} onClick={discard}>
          Discard changes
        </Button>
      </div>
    </form>
  );
}

export default function SettingsPage() {
  const settings = useQuery({
    queryKey: keys.settings(),
    queryFn: () => unwrap(api.GET("/api/settings")),
  });
  return (
    <Page title="Settings" context="Planner and practice settings, and the theme.">
      {settings.isPending && <Skeleton label="Loading settings" variant="rows" />}
      {settings.isError && (
        <ProblemMessage error={settings.error} onRetry={() => void settings.refetch()} />
      )}
      {settings.isSuccess && <SettingsEditor saved={settings.data} />}
      <div className="max-w-2xl">
        <Panel title="Appearance">
          <ThemeControl />
        </Panel>
      </div>
    </Page>
  );
}
