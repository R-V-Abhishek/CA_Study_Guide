import { sourcePageHref } from "../../lib/links";

export type SourceCiteProps = {
  documentId: number;
  /** 1-based page in the document. */
  page: number;
  /** The printed page reference, e.g. "p. 10.17" or "pp. 10.18–10.19". */
  label: string;
};

/** A link that opens the cited source page (F1's reader route). */
export function SourceCite({ documentId, page, label }: SourceCiteProps) {
  return (
    <a className="cite" href={sourcePageHref(documentId, page)}>
      {label}
    </a>
  );
}
