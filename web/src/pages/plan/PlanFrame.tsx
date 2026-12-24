import type { ReactNode } from "react";
import { NavLink } from "react-router";
import { Page } from "../../ui";

const SECTIONS = [
  { to: "/plan/calendar", label: "Calendar" },
  { to: "/plan/topics", label: "Mark topics" },
  { to: "/plan/draft", label: "Change plan" },
];

/** The h1 stays "Plan" on every sub-page; the section navigation sits beside it. */
export function PlanFrame({ context, children }: { context?: ReactNode; children: ReactNode }) {
  return (
    <Page
      title="Plan"
      {...(context !== undefined ? { context } : {})}
      actions={
        <nav aria-label="Plan sections" className="view-links">
          {SECTIONS.map((section) => (
            <NavLink key={section.to} to={section.to}>
              {section.label}
            </NavLink>
          ))}
        </nav>
      }
    >
      {children}
    </Page>
  );
}
