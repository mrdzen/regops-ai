// TanStack Query hooks over the API: the server state of every page.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isApiError, unwrap } from "./client";
import type { Investigation } from "./types";

export const keys = {
  cases: ["demo-cases"] as const,
  myRuns: ["investigations", "mine"] as const,
  run: (id: string) => ["investigations", id] as const,
  report: (id: string) => ["investigations", id, "report"] as const,
  benchmarks: ["benchmarks"] as const,
};

/** While a run is queued or running the page polls it: the event stream carries steps, not the run's status. */
export const POLL_MS = 2000;

export function isFinal(run: Investigation | undefined): boolean {
  return run !== undefined && ["completed", "failed", "cancelled"].includes(run.execution_status);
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
      qc.setQueryData(keys.run(run.id), run);
      void qc.invalidateQueries({ queryKey: keys.myRuns });
    },
  });
}

/** Ask a run to stop. A 409 means it finished meanwhile: the run is read again. */
export function useCancelRun(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/investigations/{run_id}/cancel", { params: { path: { run_id: id } } })),
    onSuccess: (run) => qc.setQueryData(keys.run(id), run),
    onError: (e) => {
      if (isApiError(e, 409)) void qc.invalidateQueries({ queryKey: keys.run(id) });
    },
  });
}
