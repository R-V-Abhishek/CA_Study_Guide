import { useEffect, useState } from "react";
import { Button, Skeleton } from "../../ui";
import type { Schemas } from "../../api/client";

type Block = Schemas["BlockOut"];

/** Pages render at 150 dpi (castudy/extract/render.py); bboxes are PDF points (72 per inch). */
export const RENDER_SCALE = 150 / 72;

export type SourcePageProps = {
  documentId: number;
  page: number;
  /** Total pages, to prefetch the next one and bound navigation. */
  pageCount?: number | undefined;
  /** Blocks to outline; those on other pages or documents are ignored. */
  highlights?: readonly Block[];
  /** Accessible description, e.g. "Source page 12 of RTP May 2026, Paper 1". */
  label: string;
};

export function pageImageUrl(documentId: number, page: number): string {
  return `/api/documents/${documentId}/pages/${page}`;
}

/**
 * A rendered source page with its blocks outlined, prefetching the next page (U3).
 * Owned by F1 lane A.
 */
export function SourcePage({
  documentId,
  page,
  pageCount,
  highlights = [],
  label,
}: SourcePageProps) {
  const src = pageImageUrl(documentId, page);
  // The natural size of the image that loaded; ignored once `src` moves to another page.
  const [loaded, setLoaded] = useState<{ src: string; width: number; height: number } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const size = loaded?.src === src ? loaded : null;
  const broken = failed === src;
  useEffect(() => {
    if (pageCount !== undefined && page < pageCount) {
      new Image().src = pageImageUrl(documentId, page + 1);
    }
  }, [documentId, page, pageCount]);
  const marks = highlights.filter((b) => b.document_id === documentId && b.page_no === page);
  return (
    <figure className="source-page">
      {!size && !broken && <Skeleton label="Loading source page" variant="block" />}
      {broken && (
        <div className="source-page-error" role="alert">
          <p>The source page could not be loaded.</p>
          <Button
            size="sm"
            onClick={() => {
              setFailed(null);
              setAttempt(attempt + 1);
            }}
          >
            Try again
          </Button>
        </div>
      )}
      <img
        key={`${src}#${attempt}`}
        src={attempt > 0 ? `${src}?retry=${attempt}` : src}
        alt={label}
        hidden={broken}
        className={size ? undefined : "source-page-pending"}
        onLoad={(event) => {
          setFailed(null);
          setLoaded({
            src,
            width: event.currentTarget.naturalWidth,
            height: event.currentTarget.naturalHeight,
          });
        }}
        onError={() => setFailed(src)}
      />
      {size &&
        marks.map((block, i) => {
          const [x0, y0, x1, y1] = block.bbox.map((v) => v * RENDER_SCALE) as [
            number,
            number,
            number,
            number,
          ];
          return (
            <span
              key={i}
              className="source-page-mark"
              aria-hidden="true"
              style={{
                left: `${(x0 / size.width) * 100}%`,
                top: `${(y0 / size.height) * 100}%`,
                width: `${((x1 - x0) / size.width) * 100}%`,
                height: `${((y1 - y0) / size.height) * 100}%`,
              }}
            />
          );
        })}
    </figure>
  );
}
