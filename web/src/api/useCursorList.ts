import { useInfiniteQuery, type QueryKey } from "@tanstack/react-query";

/** A cursor page as every list operation returns it (`DocumentList`, `ItemList`, ...). */
export type CursorPage<T> = { items: T[]; next_cursor: string | null };

export type CursorList<T> = {
  items: T[];
  hasMore: boolean;
  loadMore: () => void;
  isPending: boolean;
  isFetchingMore: boolean;
  error: unknown;
  refetch: () => void;
};

/**
 * Infinite cursor pages (F1/F2 contract 4). `fetchPage` gets the previous page's `next_cursor`
 * (undefined for the first page) and returns the page, usually through `unwrap(api.GET(...))`.
 */
export function useCursorList<T>(
  key: QueryKey,
  fetchPage: (cursor: string | undefined) => Promise<CursorPage<T>>,
): CursorList<T> {
  const query = useInfiniteQuery({
    queryKey: key,
    queryFn: ({ pageParam }) => fetchPage(pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last: CursorPage<T>) => last.next_cursor ?? undefined,
  });
  return {
    items: query.data?.pages.flatMap((page) => page.items) ?? [],
    hasMore: query.hasNextPage,
    loadMore: () => void query.fetchNextPage(),
    isPending: query.isPending,
    isFetchingMore: query.isFetchingNextPage,
    error: query.error,
    refetch: () => void query.refetch(),
  };
}
