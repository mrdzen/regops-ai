// TanStack Query hooks over the API: the server state of every page.
import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isApiError, unwrap } from "./client";
import type { ExecutionStatus, Investigation } from "./types";

// Each kind of data has its own root, so no key is a prefix of another: a run id from the URL (even "mine") never
// meets the list's cache entry, and invalidating a run leaves its report alone.
export const keys = {
  cases: ["demo-cases"] as const,
  myRuns: ["investigations", "list"] as const,
  run: (id: string) => ["investigations", "detail", id] as const,
  report: (id: string) => ["investigations", "report", id] as const,
  benchmarks: ["benchmarks"] as const,
};

/** While a run is queued or running the page polls it: the event stream carries steps, not the run's status. */
const POLL_MS = 2000;

/** Put a run read from another source (the stream's `end`, a cancel's answer) into the cache. A poll already in
 * flight is cancelled first, so its older answer cannot land afterwards and overwrite the newer run. */
export function putRun(qc: QueryClient, run: Investigation): void {
  void qc.cancelQueries({ queryKey: keys.run(run.id), exact: true });
  qc.setQueryData(keys.run(run.id), run);
}

const FINAL: ReadonlySet<ExecutionStatus> = new Set(["completed", "failed", "cancelled"]);

/** A run that will not change any more; a queued or running one is still polled. */
export function isFinal(run: Investigation): boolean {
  return FINAL.has(run.execution_status);
}

export function useCases() {
  return useQuery({
    queryKey: keys.cases,
    queryFn: async () => unwrap(await api.GET("/api/v1/demo-cases")).items,
    staleTime: Infinity,
  });
}

export function useMyRuns() {
  return useQuery({
    queryKey: keys.myRuns,
    queryFn: async () => unwrap(await api.GET("/api/v1/investigations")).items,
  });
}

export function useRun(id: string) {
  return useQuery({
    queryKey: keys.run(id),
    queryFn: async () => unwrap(await api.GET("/api/v1/investigations/{run_id}", { params: { path: { run_id: id } } })),
    refetchInterval: (q) => (q.state.data && !isFinal(q.state.data) ? POLL_MS : false),
    retry: (n, e) => !isApiError(e, 404) && !isApiError(e, 422) && n < 2,
  });
}

/** The report of a completed run. A 409 (not finished yet) is retried after the next status read; any other error
 * is shown as "Report unavailable". */
export function useReport(id: string, enabled: boolean) {
  return useQuery({
    queryKey: keys.report(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/investigations/{run_id}/report", { params: { path: { run_id: id } } })),
    enabled,
    staleTime: Infinity,
    retry: (n, e) => isApiError(e, 409) && n < 5,
    retryDelay: POLL_MS,
  });
}

export function useBenchmarks() {
  return useQuery({
    queryKey: keys.benchmarks,
    queryFn: async () => unwrap(await api.GET("/api/v1/benchmarks")),
    staleTime: Infinity,
    retry: false,
  });
}

/** Start a live run. The caller passes one Idempotency-Key per start attempt and reuses it after a network failure,
 * so a run the server did create is returned (200) instead of a second, billable one. */
export function useStartRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ caseId, key }: { caseId: string; key: string }) =>
      unwrap(
        await api.POST("/api/v1/investigations", {
          body: { case_id: caseId },
          params: { header: { "idempotency-key": key } },
        }),
      ),
    onSuccess: (run) => {
      putRun(qc, run);
      void qc.invalidateQueries({ queryKey: keys.myRuns, exact: true });
    },
  });
}

/** Ask a run to stop. A 409 means it finished meanwhile: the run is read again. */
export function useCancelRun(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/investigations/{run_id}/cancel", { params: { path: { run_id: id } } })),
    onSuccess: (run) => putRun(qc, run),
    onError: (e) => {
      if (isApiError(e, 409)) void qc.invalidateQueries({ queryKey: keys.run(id), exact: true });
    },
  });
}
