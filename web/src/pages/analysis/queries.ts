import { useQuery } from "@tanstack/react-query";
import { api, ApiProblem, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { isNotBuilt } from "./analysisLogic";

/**
 * The client retries 5xx. A 501 (not built) is final, so it is not retried: the view says so at
 * once instead of after the backoff.
 */
function retry(failures: number, error: unknown): boolean {
  if (isNotBuilt(error)) return false;
  if (error instanceof ApiProblem && error.status < 500) return false;
  return failures < 2;
}

export function useSlots(paper: number) {
  return useQuery({
    retry,
    queryKey: keys.analysisSlots(paper),
    queryFn: () =>
      unwrap(api.GET("/api/analysis/papers/{paper}/slots", { params: { path: { paper } } })),
  });
}

export function useChapters(paper: number) {
  return useQuery({
    retry,
    queryKey: keys.analysisChapters(paper),
    queryFn: () =>
      unwrap(api.GET("/api/analysis/papers/{paper}/chapters", { params: { path: { paper } } })),
  });
}

export function useProvisions(paper: number) {
  return useQuery({
    retry,
    queryKey: keys.analysisProvisions(paper),
    queryFn: () =>
      unwrap(api.GET("/api/analysis/papers/{paper}/provisions", { params: { path: { paper } } })),
  });
}

export function useOverlap(paper: number) {
  return useQuery({
    retry,
    queryKey: keys.analysisOverlap(paper),
    queryFn: () =>
      unwrap(api.GET("/api/analysis/papers/{paper}/overlap", { params: { path: { paper } } })),
  });
}

export function useChapterComments(paper: number, chapter: number | null) {
  return useQuery({
    retry,
    queryKey: keys.analysisComments(paper, chapter),
    queryFn: () =>
      unwrap(
        api.GET("/api/analysis/papers/{paper}/comments", {
          params: { path: { paper }, query: chapter === null ? {} : { chapter } },
        }),
      ),
  });
}

export function useRisk() {
  return useQuery({
    retry,
    queryKey: keys.analysisRisk(),
    queryFn: () => unwrap(api.GET("/api/analysis/me/risk")),
  });
}

export function useMockAnalysis(mockId: number) {
  return useQuery({
    retry,
    queryKey: keys.analysisMock(mockId),
    queryFn: () =>
      unwrap(api.GET("/api/analysis/mocks/{mock_id}", { params: { path: { mock_id: mockId } } })),
  });
}

export function useExamLinks(itemId: number) {
  return useQuery({
    retry,
    queryKey: keys.examLinks(itemId),
    queryFn: () =>
      unwrap(api.GET("/api/items/{item_id}/exam-links", { params: { path: { item_id: itemId } } })),
  });
}

export function useItemComments(itemId: number) {
  return useQuery({
    retry,
    queryKey: keys.examinerComments(itemId),
    queryFn: () =>
      unwrap(
        api.GET("/api/items/{item_id}/examiner-comments", {
          params: { path: { item_id: itemId } },
        }),
      ),
  });
}
