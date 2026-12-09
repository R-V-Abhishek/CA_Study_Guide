import { useMutation } from "@tanstack/react-query";
import { api, invalidate, queryClient, unwrap } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { useToast } from "../../ui";

/** Tag an item by hand (`PUT /items/:id/tags`); calls `onDone` after the cache is refreshed. */
export function useTagItem(onDone?: () => void) {
  const toast = useToast();
  return useMutation({
    mutationFn: ({ itemId, conceptId }: { itemId: number; conceptId: number }) =>
      unwrap(
        api.PUT("/api/items/{item_id}/tags", {
          params: { path: { item_id: itemId } },
          body: { concept_id: conceptId },
        }),
      ),
    onSuccess: async (item) => {
      queryClient.setQueryData(keys.item(item.id), item);
      await invalidate(STALE_AFTER.content);
      toast.show({
        message: `Tagged ${item.number} with ${item.primary_concept?.title ?? "the concept"}`,
      });
      onDone?.();
    },
    onError: (error) => toast.show({ message: `Could not tag: ${error.message}`, tone: "error" }),
  });
}
