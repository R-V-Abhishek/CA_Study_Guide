import type { ReactNode } from "react";
import { Link } from "react-router";

export type TextLinkProps = {
  to: string;
  children: ReactNode;
  /** Row and inline actions in dense lists: no underline until hover or focus. */
  quiet?: boolean;
};

/** The one in-app text link style (F12 polish C3): ledger blue, underlined in prose. */
export function TextLink({ to, children, quiet = false }: TextLinkProps) {
  return (
    <Link to={to} className={quiet ? "text-link text-link-quiet" : "text-link"}>
      {children}
    </Link>
  );
}
