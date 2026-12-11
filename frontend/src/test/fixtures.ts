// The six recorded replays, the catalog and the published eval4 summary, imported (not copied) from the repository.
import summaryJson from "@fixtures/benchmarks/eval4/summary.json";
import catalogJson from "@fixtures/datasets/demo/catalog.json";
import E65 from "@fixtures/datasets/demo/runs/E65.json";
import N01 from "@fixtures/datasets/demo/runs/N01.json";
import N01_TRAP from "@fixtures/datasets/demo/runs/N01_TRAP.json";
import P01_FILED from "@fixtures/datasets/demo/runs/P01_FILED.json";
import P01_PRE from "@fixtures/datasets/demo/runs/P01_PRE.json";
import P02 from "@fixtures/datasets/demo/runs/P02.json";
import type { BenchmarkSummary } from "../api/types";
import { catalogOf, type CatalogDoc, type ReplayDoc } from "./responses";

export const replays = { E65, N01, N01_TRAP, P01_FILED, P01_PRE, P02 } as unknown as Record<
  "E65" | "N01" | "N01_TRAP" | "P01_FILED" | "P01_PRE" | "P02",
  ReplayDoc
>;
export const catalog = catalogOf(catalogJson as unknown as CatalogDoc);
export const summary = summaryJson as unknown as BenchmarkSummary;
