import { useEffect, useId, useRef, type ReactNode } from "react";
import { Button, IconButton } from "./Button";
import { ProblemMessage } from "./States";

export type DialogProps = {
  open: boolean;
  title: string;
  /** Called on Escape, the close button or a backdrop click. */
  onClose: () => void;
  description?: ReactNode;
  children?: ReactNode;
  /** Buttons for the footer; the primary action goes last. */
  actions?: ReactNode;
};

/** A modal dialog (native <dialog>: focus is trapped and returned on close). */
export function Dialog({ open, title, onClose, description, children, actions }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby={titleId}
      aria-describedby={description !== undefined ? descriptionId : undefined}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      {open && (
        <>
          <h2 id={titleId}>{title}</h2>
          {description !== undefined && <div id={descriptionId}>{description}</div>}
          {children}
          {actions !== undefined && <div className="dialog-actions">{actions}</div>}
          <span className="dialog-close">
            <IconButton label="Close" icon="close" onClick={onClose} />
          </span>
        </>
      )}
    </dialog>
  );
}

export type ConfirmDialogProps = {
  open: boolean;
  /** States the action, e.g. "Unmark 3 topics?" */
  title: string;
  /** What will change, shown before confirming (the preview pattern F2's unmark uses). */
  children: ReactNode;
  /** The action in plain words, e.g. "Unmark 3 topics". */
  confirmLabel: string;
  cancelLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
  /** A failed confirm (e.g. an ApiProblem), shown inside the dialog. */
  error?: unknown;
};

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
  busy = false,
  error,
}: ConfirmDialogProps) {
  return (
    <Dialog
      open={open}
      title={title}
      onClose={onCancel}
      actions={
        <>
          <Button variant="quiet" onClick={onCancel} disabled={busy}>
            {cancelLabel}
          </Button>
          <Button variant="primary" onClick={onConfirm} busy={busy}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="dialog-preview">{children}</div>
      {error !== undefined && error !== null && <ProblemMessage error={error} />}
    </Dialog>
  );
}
