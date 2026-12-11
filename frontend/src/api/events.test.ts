import { describe, expect, it } from "vitest";
import { replays } from "../test/fixtures";
import { eventsOf } from "../test/responses";
import { addStep } from "./events";

describe("addStep", () => {
  const [a, b, c] = eventsOf(replays.E65);

  it("keeps steps in seq order and ignores a repeated seq", () => {
    let steps = addStep([], c!);
    steps = addStep(steps, a!);
    steps = addStep(steps, b!);
    steps = addStep(steps, { ...a!, node: "changed" });
    expect(steps.map((s) => s.seq)).toEqual([1, 2, 3]);
    expect(steps[0]!.node).toBe("baseline");
  });
});
