import { describe, expect, it } from "vitest";
import { companyUrl, filingUrl, isSecUrl } from "./sec";

describe("isSecUrl", () => {
  it("accepts https://www.sec.gov/ only", () => {
    expect(isSecUrl("https://www.sec.gov/Archives/edgar/data/1/000000000125000001/main.htm")).toBe(true);
  });

  it.each([
    "http://www.sec.gov/Archives/x.htm",
    "https://sec.gov/x",
    "https://www.sec.gov.evil.example/x",
    "https://www.sec.gov@evil.example/x",
    "https://user:pw@www.sec.gov/x",
    "javascript:alert(1)",
    "https://example.com/?https://www.sec.gov/",
    "",
  ])("refuses %s", (url) => {
    expect(isSecUrl(url)).toBe(false);
  });

  it("refuses a missing URL", () => {
    expect(isSecUrl(null)).toBe(false);
  });
});

describe("SEC links", () => {
  it("builds the company and filing pages", () => {
    expect(companyUrl("0000320193")).toBe("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000320193");
    expect(filingUrl("0000320193", "0000320193-24-000123")).toBe(
      "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/0000320193-24-000123-index.htm",
    );
    expect(isSecUrl(filingUrl("1", "0000000001-25-000001"))).toBe(true);
  });
});
