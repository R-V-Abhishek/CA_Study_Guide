export type PassNo = 1 | 2 | 3 | 4;

/** outdated: red, "may be outdated"; auto: completed by the cascade; pass: first read or a revision. */
export type BadgeProps = { kind: "outdated" } | { kind: "auto" } | { kind: "pass"; pass: PassNo };

export const PASS_LABELS: Record<PassNo, string> = {
  1: "First read",
  2: "Revision 1",
  3: "Revision 2",
  4: "Revision 3",
};

export function Badge(props: BadgeProps) {
  const text =
    props.kind === "outdated"
      ? "may be outdated"
      : props.kind === "auto"
        ? "auto"
        : PASS_LABELS[props.pass];
  return <span className={`badge badge-${props.kind}`}>{text}</span>;
}
