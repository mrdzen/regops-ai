import { describe, expect, it } from "vitest";
import openapi from "../../openapi.json";
import {
  CAUSE_LABELS,
  EXECUTION_LABELS,
  NODES,
  nodeLabel,
  PAIR_LABELS,
  RESULT_LABELS,
  STOP_REASON_LABELS,
} from "./labels";

type Prop = { enum?: string[]; anyOf?: { enum?: string[] }[] };
const schemas = openapi.components.schemas as unknown as Record<string, { properties: Record<string, Prop> }>;

function enumOf(model: string, prop: string): string[] {
  const p = schemas[model]?.properties[prop];
  const values = p?.enum ?? p?.anyOf?.flatMap((a) => a.enum ?? []);
  if (!values?.length) throw new Error(`no enum at ${model}.${prop}`);
  return values;
}

describe("labels cover exactly the API's values", () => {
  it.each([
    ["Report", "status", RESULT_LABELS],
    ["InvestigationOut", "execution_status", EXECUTION_LABELS],
    ["Cause", "label", CAUSE_LABELS],
    ["Report", "stop_reason", STOP_REASON_LABELS],
    ["Comparison", "pair_label", PAIR_LABELS],
  ])("%s.%s", (model, prop, table) => {
    expect(Object.keys(table).sort()).toEqual([...enumOf(model, prop)].sort());
  });

  it("labels a claim's support with the cause labels", () => {
    for (const support of enumOf("Claim", "support")) expect(Object.keys(CAUSE_LABELS)).toContain(support);
  });

  it("uses the product owner's wording (Q5)", () => {
    expect(RESULT_LABELS.no_correction_found).toBe("No correction found in the filings examined");
    expect(CAUSE_LABELS.quoted).toContain("support not checked");
    expect(CAUSE_LABELS.unknown).toBe("Cause unknown");
    expect(EXECUTION_LABELS.failed).toBe("Run failed (technical)");
  });

  it("names the eight graph nodes and shows an unknown node by its raw name", () => {
    expect(NODES).toHaveLength(8);
    expect(nodeLabel("final_gate")).toBe("Citation check");
    expect(nodeLabel("mystery_node")).toBe("mystery_node");
  });
});
