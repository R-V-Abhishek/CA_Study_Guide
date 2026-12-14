/** Query and mutation hooks for the revision-sheet endpoints (API 1.6.0, R1 lane C). */
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, invalidate, unwrap, type Schemas } from "./client";
import { keys, STALE_AFTER } from "./keys";

export type SheetList = Schemas["SheetList"];
export type SheetListEntry = Schemas["SheetListEntry"];
export type SheetOut = Schemas["SheetOut"];
export type SheetSectionOut = Schemas["SheetSectionOut"];
export type SheetBlockOut = Schemas["SheetBlockOut"];
export type SheetCiteOut = Schemas["SheetCiteOut"];

export function useSheetList(paper: number | null) {
  return useQuery({
    queryKey: keys.sheets(paper),
    queryFn: () =>
      unwrap(api.GET("/api/sheets", { params: { query: paper === null ? {} : { paper } } })),
  });
}

export function useSheet(id: number, enabled = true) {
  return useQuery({
    queryKey: keys.sheet(id),
    queryFn: () =>
      unwrap(api.GET("/api/sheets/{sheet_id}", { params: { path: { sheet_id: id } } })),
    enabled,
  });
}

/** Flag one block of a sheet; the owner's reason goes to the "needs attention" list. */
export function useFlagBlock() {
  return useMutation({
    mutationFn: ({ blockId, reason }: { blockId: number; reason: string }) =>
      unwrap(
        api.POST("/api/sheets/blocks/{block_id}/flags", {
          params: { path: { block_id: blockId } },
          body: { reason },
        }),
      ),
    onSuccess: () => invalidate(STALE_AFTER.content),
  });
}
