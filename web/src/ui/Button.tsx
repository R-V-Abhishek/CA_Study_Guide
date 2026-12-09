import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

type NativeButton = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className" | "style">;

export type ButtonProps = NativeButton & {
  /** primary: the one main action; secondary: outlined; quiet: text only. */
  variant?: "primary" | "secondary" | "quiet";
  size?: "md" | "sm";
  /** Shows progress and disables the button (aria-busy). */
  busy?: boolean;
  children: ReactNode;
};

export function Button({
  variant = "secondary",
  size = "md",
  busy = false,
  type = "button",
  disabled,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      type={type}
      className={`btn btn-${variant} btn-${size}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
    >
      {busy && <span className="btn-spinner" aria-hidden="true" />}
      {children}
    </button>
  );
}

export type ButtonLinkProps = {
  href: string;
  variant?: "primary" | "secondary" | "quiet";
  children: ReactNode;
};

/** Navigation that looks like a button, e.g. "Sign in with Google" (a full-page link). */
export function ButtonLink({ href, variant = "primary", children }: ButtonLinkProps) {
  return (
    <a href={href} className={`btn btn-${variant} btn-md`}>
      {children}
    </a>
  );
}

export type IconButtonProps = Omit<NativeButton, "children" | "aria-label"> & {
  /** Required accessible name, also shown as a tooltip. */
  label: string;
  icon: IconName;
};

export function IconButton({ label, icon, type = "button", ...rest }: IconButtonProps) {
  return (
    <button {...rest} type={type} className="icon-btn" aria-label={label} title={label}>
      <Icon name={icon} />
    </button>
  );
}
