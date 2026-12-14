import type { MouseEvent } from "react";
import { sourcePageHref } from "../../lib/links";

export type SourceCiteProps = {
  documentId: number;
  /** 1-based page in the document. */
  page: number;
  /** The printed page reference, e.g. "p. 10.17" or "pp. 10.18–10.19". */
  label: string;
  /** Open the page beside the sheet instead of leaving it (a modified click still follows the link). */
  onOpen?: (documentId: number, page: number) => void;
};

/** A link that opens the cited source page (F1's reader route). */
export function SourceCite({ documentId, page, label, onOpen }: SourceCiteProps) {
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!onOpen || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    onOpen(documentId, page);
  };
  return (
    <a className="cite" href={sourcePageHref(documentId, page)} onClick={open}>
      {label}
    </a>
  );
}
