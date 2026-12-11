import { describe, expect, it } from "vitest";
import type { RunEvent } from "../api/types";
import { replays } from "../test/fixtures";
import { eventsOf } from "../test/responses";
import { graphState } from "./graph";

const e65 = eventsOf(replays.E65);
const trap = eventsOf(replays.N01_TRAP);

describe("graphState", () => {
  it("gives E65 the agent path with two research cycles", () => {
    const g = graphState(e65);
    expect(g.visited).toEqual(["baseline", "route", "plan", "act", "verify", "report", "final_gate", "persist"]);
    expect(g.edges).toContain("verify->plan");
    expect(g.edges).toContain("verify->report");
    expect(g.edges).not.toContain("route->final_gate");
    expect(g.cycles).toBe(2);
    expect(g.deterministic).toBe(false);
    expect(g.last).toBe("persist");
  });

  it("gives N01_TRAP the deterministic branch", () => {
    const g = graphState(trap);
    expect(g.visited).toEqual(["baseline", "route", "final_gate", "persist"]);
    expect(g.edges).toEqual(["baseline->route", "route->final_gate", "final_gate->persist"]);
    expect(g.deterministic).toBe(true);
    expect(g.cycles).toBe(0);
  });

  it("marks the last finished node of a running run and nothing after it", () => {
    const g = graphState(e65.slice(0, 5)); // baseline, route, plan, act, verify
    expect(g.last).toBe("verify");
    expect(g.visited).not.toContain("report");
    expect(g.edges).not.toContain("verify->plan");
  });

  it("keeps an unknown node out of the graph without failing", () => {
    const odd = { ...e65[0], seq: 99, node: "mystery" } as RunEvent;
    const g = graphState([...e65.slice(0, 2), odd]);
    expect(g.unknown).toEqual(["mystery"]);
    expect(g.last).toBe("route");
  });

  it("is empty before any step", () => {
    expect(graphState([])).toMatchObject({ visited: [], edges: [], last: null, cycles: 0, deterministic: false });
  });
});
