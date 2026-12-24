import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { ApiProblem, api, invalidate, unwrap } from "../../api/client";
import { STALE_AFTER } from "../../api/keys";
import { useToast } from "../../ui";
import type { ChapterRow } from "./chapterRows";

type Change = { row: ChapterRow; done: boolean; includeEarlier: boolean };

/**
 * Ticking a chapter marks only the topics planned for it (U1 contract C1). When an earlier pass
 * isn't marked, `ask` holds the row so the page can offer to mark both (owner decision D1).
 */
export function useEntryMarks() {
  const toast = useToast();
  const [ask, setAsk] = useState<ChapterRow | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const mutation = useMutation({
    mutationFn: ({ row, done, includeEarlier }: Change) => {
      const body = { entry_ids: row.ids, include_earlier: includeEarlier, apply: true };
      return unwrap(
        done
          ? api.POST("/api/study/entry-marks", { body })
          : api.POST("/api/study/entry-marks/undo", { body }),
      );
    },
    onSuccess: (_result, change) => {
      setAsk(null);
      setProblem(null);
      toast.show({
        message: change.done ? `Marked ${change.row.title}` : `Unmarked ${change.row.title}`,
        ...(change.done
          ? { action: { label: "Undo", onClick: () => mutate({ ...change, done: false }) } }
          : {}),
      });
      return invalidate(STALE_AFTER.study);
    },
    onError: (error, change) => {
      const missingEarlier =
        error instanceof ApiProblem && error.code === "pass_order" && change.done;
      if (missingEarlier && !change.includeEarlier) setAsk(change.row);
      else setProblem(error);
    },
  });
  const { mutate } = mutation;
  return {
    set: (row: ChapterRow, done: boolean) => mutate({ row, done, includeEarlier: false }),
    ask,
    confirm: () => ask && mutate({ row: ask, done: true, includeEarlier: true }),
    cancel: () => setAsk(null),
    busyKey: mutation.isPending ? mutation.variables.row.key : null,
    problem,
  };
}

export type EntryMarks = ReturnType<typeof useEntryMarks>;
