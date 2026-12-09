import { useId, type ReactNode } from "react";

export type FieldOption = { value: string; label: string };

type FieldCommon = {
  label: string;
  /** The request-body field name; `ApiProblem.fieldErrors()` keys match it. */
  name: string;
  /** A field error (e.g. from a 422); sets aria-invalid and is announced with the field. */
  error?: string | undefined;
  hint?: ReactNode;
  required?: boolean;
  disabled?: boolean;
};

function describedBy(...ids: (string | false | undefined)[]): string | undefined {
  const joined = ids.filter(Boolean).join(" ");
  return joined || undefined;
}

export type TextFieldProps = FieldCommon & {
  type?: "text" | "number" | "date" | "email";
  value: string;
  onChange: (value: string) => void;
  min?: number | string;
  max?: number | string;
  step?: number | string;
  placeholder?: string;
  autoComplete?: string;
  inputMode?: "text" | "numeric" | "decimal";
};

export function TextField({
  label,
  name,
  error,
  hint,
  required,
  disabled,
  type = "text",
  value,
  onChange,
  ...input
}: TextFieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        {...input}
        id={id}
        name={name}
        type={type}
        value={value}
        required={required}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hint !== undefined && `${id}-hint`, error && `${id}-err`)}
        onChange={(event) => onChange(event.target.value)}
      />
      {hint !== undefined && (
        <span className="field-hint" id={`${id}-hint`}>
          {hint}
        </span>
      )}
      {error && (
        <span className="field-error" id={`${id}-err`}>
          {error}
        </span>
      )}
    </div>
  );
}

export type SelectFieldProps = FieldCommon & {
  value: string;
  options: readonly FieldOption[];
  onChange: (value: string) => void;
};

export function SelectField({
  label,
  name,
  error,
  hint,
  required,
  disabled,
  value,
  options,
  onChange,
}: SelectFieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        name={name}
        value={value}
        required={required}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hint !== undefined && `${id}-hint`, error && `${id}-err`)}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {hint !== undefined && (
        <span className="field-hint" id={`${id}-hint`}>
          {hint}
        </span>
      )}
      {error && (
        <span className="field-error" id={`${id}-err`}>
          {error}
        </span>
      )}
    </div>
  );
}

export type CheckboxFieldProps = Omit<FieldCommon, "required"> & {
  checked: boolean;
  onChange: (checked: boolean) => void;
};

export function CheckboxField({
  label,
  name,
  error,
  hint,
  disabled,
  checked,
  onChange,
}: CheckboxFieldProps) {
  const id = useId();
  return (
    <div className="field field-checkbox">
      <label htmlFor={id}>
        <input
          id={id}
          name={name}
          type="checkbox"
          checked={checked}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(hint !== undefined && `${id}-hint`, error && `${id}-err`)}
          onChange={(event) => onChange(event.target.checked)}
        />{" "}
        {label}
      </label>
      {hint !== undefined && (
        <span className="field-hint" id={`${id}-hint`}>
          {hint}
        </span>
      )}
      {error && (
        <span className="field-error" id={`${id}-err`}>
          {error}
        </span>
      )}
    </div>
  );
}

export type CheckboxGroupProps = FieldCommon & {
  values: readonly string[];
  options: readonly FieldOption[];
  onChange: (values: string[]) => void;
};

export function CheckboxGroup({
  label,
  name,
  error,
  hint,
  disabled,
  values,
  options,
  onChange,
}: CheckboxGroupProps) {
  const id = useId();
  const toggle = (value: string, on: boolean) =>
    onChange(options.map((o) => o.value).filter((v) => (v === value ? on : values.includes(v))));
  return (
    <fieldset
      className="field field-group"
      disabled={disabled}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy(hint !== undefined && `${id}-hint`, error && `${id}-err`)}
    >
      <legend>{label}</legend>
      <div className="field-options">
        {options.map((option) => (
          <label key={option.value}>
            <input
              type="checkbox"
              name={name}
              value={option.value}
              checked={values.includes(option.value)}
              onChange={(event) => toggle(option.value, event.target.checked)}
            />{" "}
            {option.label}
          </label>
        ))}
      </div>
      {hint !== undefined && (
        <span className="field-hint" id={`${id}-hint`}>
          {hint}
        </span>
      )}
      {error && (
        <span className="field-error" id={`${id}-err`}>
          {error}
        </span>
      )}
    </fieldset>
  );
}
