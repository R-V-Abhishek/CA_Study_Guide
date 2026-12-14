import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { SourcePage } from "../../features";
import { sourcePageHref } from "../../lib/links";
import { Button, IconButton, ProblemMessage, TextLink } from "../../ui";

export type OpenPage = { documentId: number; page: number };

/**
 * The cited source page, beside the sheet (the reader's split). The page is shown by its
 * printed folio when the sheet knows it, else as "p. N of the file".
 */
export function SourcePanel({
  open,
  folios,
  onMove,
  onClose,
}: {
  open: OpenPage;
  /** Printed folios by `document:page`, from the sheet's own citations. */
  folios: ReadonlyMap<string, string>;
  onMove: (page: number) => void;
  onClose: () => void;
}) {
  const doc = useQuery({
    queryKey: keys.document(open.documentId),
    queryFn: () =>
      unwrap(
        api.GET("/api/documents/{document_id}", {
          params: { path: { document_id: open.documentId } },
        }),
      ),
  });
  const folio = folios.get(`${open.documentId}:${open.page}`);
  const where = folio ? `p. ${folio}` : `p. ${open.page} of the file`;
  const count = doc.data?.page_count;
  return (
    <aside className="sheet-source" aria-label="Source page">
      <div className="sheet-source-head">
        <p className="sheet-source-title">
          <strong>Source:</strong> {doc.data?.title ?? "document"}, {where}
        </p>
        <IconButton label="Close source page" icon="close" onClick={onClose} />
      </div>
      <nav className="page-nav" aria-label="Source page navigation">
        <Button size="sm" disabled={open.page <= 1} onClick={() => onMove(open.page - 1)}>
          Previous page
        </Button>
        <span className="page-nav-where">
          Page {open.page}
          {count !== undefined && ` of ${count}`}
        </span>
        <Button
          size="sm"
          disabled={count === undefined || open.page >= count}
          onClick={() => onMove(open.page + 1)}
        >
          Next page
        </Button>
        <TextLink to={sourcePageHref(open.documentId, open.page)}>Open on its own</TextLink>
      </nav>
      {doc.isError && <ProblemMessage error={doc.error} onRetry={() => void doc.refetch()} />}
      <SourcePage
        documentId={open.documentId}
        page={open.page}
        {...(count !== undefined ? { pageCount: count } : {})}
        label={`Source page ${where}`}
      />
    </aside>
  );
}
