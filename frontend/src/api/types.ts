// Named aliases for the generated API types (src/api/schema.d.ts, from openapi.json). Status unions are taken from
// the properties: OpenAPI inlines the enums, so there is no separate status component.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Report = Schemas["Report"];
export type ResultStatus = Report["status"];
export type StopReason = NonNullable<Report["stop_reason"]>;
export type Comparison = Schemas["Comparison"];
export type FactSummary = Schemas["FactSummary"];
export type PairLabel = Comparison["pair_label"];
export type Cause = Schemas["Cause"];
export type CauseLabel = Cause["label"];
export type Claim = Schemas["Claim"];
export type ClaimSupport = Claim["support"];
export type RemovedClaim = Schemas["RemovedClaim"];
export type Evidence = Schemas["EvidenceOut"];
export type Investigation = Schemas["InvestigationOut"];
export type ExecutionStatus = Investigation["execution_status"];
export type RunEvent = Schemas["RunEventOut"];
export type Counters = Schemas["Counters"];
export type DemoCase = Schemas["DemoCase"];
export type CaseInputs = Schemas["CaseInputs"];
export type BenchmarkSummary = Schemas["BenchmarkSummary"];
export type RunScore = Schemas["RunScore"];
export type ApiErrorBody = Schemas["ErrorOut"];
