/**
 * Links that cross page owners (frozen in F0). F1 implements the source-page route; the
 * sheet components (R1) and the reader link to it through this helper.
 */
export function sourcePageHref(documentId: number, page: number): string {
  return `/library/documents/${documentId}/pages/${page}`;
}
