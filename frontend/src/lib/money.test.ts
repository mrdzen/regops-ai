import { describe, expect, it } from "vitest";
import { formatCost, formatDecimal, formatMoney, NOT_AVAILABLE, orNotAvailable } from "./money";

describe("formatDecimal", () => {
  it.each([
    ["0", "0"],
    ["264000", "264,000"],
    ["1699000", "1,699,000"],
    ["-909332", "-909,332"],
    ["1234.5678", "1,234.5678"],
    ["-0.25", "-0.25"],
    ["123", "123"],
  ])("%s -> %s", (input, out) => {
    expect(formatDecimal(input)).toBe(out);
  });

  it("keeps every digit of a value above 2^53", () => {
    // 2^53 = 9007199254740992; a Number would round this to ...993 -> ...992.
    expect(formatDecimal("9007199254740993")).toBe("9,007,199,254,740,993");
    expect(formatDecimal("-123456789012345678901.000001")).toBe("-123,456,789,012,345,678,901.000001");
  });

  it("shows a missing value as not available, never as zero", () => {
    expect(formatDecimal(null)).toBe(NOT_AVAILABLE);
    expect(formatDecimal(undefined)).toBe(NOT_AVAILABLE);
    expect(formatMoney(null, "USD")).toBe(NOT_AVAILABLE);
    expect(formatCost(null)).toBe(NOT_AVAILABLE);
    expect(orNotAvailable(null)).toBe(NOT_AVAILABLE);
    expect(orNotAvailable(0)).toBe("0");
  });

  it("shows a string that is not a plain decimal as it is, never as NaN", () => {
    for (const odd of ["abc", "1e9", "", "1,000", " 12"]) {
      expect(formatDecimal(odd)).toBe(odd);
      expect(formatDecimal(odd)).not.toContain("NaN");
    }
    expect(formatCost("n/a")).toBe("n/a");
  });
});

describe("formatMoney and formatCost", () => {
  it("adds the unit or the dollar sign without touching the digits", () => {
    expect(formatMoney("1435000", "USD")).toBe("1,435,000 USD");
    expect(formatCost("0.25662525")).toBe("$0.25662525");
    expect(formatCost("-1.5")).toBe("-$1.5");
  });
});
