export type IconName =
  | "today"
  | "plan"
  | "library"
  | "practice"
  | "mocks"
  | "analysis"
  | "revise"
  | "attention"
  | "settings"
  | "sign-out"
  | "expand"
  | "collapse"
  | "close"
  | "external"
  | "search"
  | "account"
  | "check";

export type IconProps = {
  name: IconName;
  /** Accessible name. Omit for a decorative icon next to visible text. */
  label?: string;
};

const PATHS: Record<IconName, string> = {
  today: "M4 5h16v15H4zM4 9h16M8 3v4M16 3v4",
  plan: "M4 6h16M4 12h10M4 18h7",
  library: "M5 4h5v16H5zM14 4l4 1-3 15-4-1z",
  practice: "M5 12l4 4 10-10",
  mocks: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2",
  analysis: "M4 20V4M4 20h16M8 16v-4M12 16V8M16 16v-6M20 16v-9",
  revise: "M4 12a8 8 0 0 1 14-5M20 12a8 8 0 0 1-14 5M18 3v4h-4M6 21v-4h4",
  attention: "M12 4l9 16H3zM12 10v4M12 17v1",
  settings: "M4 7h10M18 7h2M4 17h4M12 17h8M14 5v4M8 15v4",
  "sign-out": "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  expand: "M9 6l6 6-6 6",
  collapse: "M6 9l6 6 6-6",
  close: "M6 6l12 12M18 6L6 18",
  search: "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15.5 15.5L20 20",
  account: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM5 20a7 7 0 0 1 14 0",
  check: "M5 12.5l4.5 4.5L19 7.5",
  external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
};

export function Icon({ name, label }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="1em"
      height="1em"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
