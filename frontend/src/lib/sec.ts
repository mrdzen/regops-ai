// Links to SEC only. A URL from a report becomes a link only when it points at https://www.sec.gov/; anything else
// is shown as text (filing and model text is untrusted).

const SEC_ORIGIN = "https://www.sec.gov";

export function isSecUrl(url: string | null | undefined): url is string {
  if (!url || !url.startsWith(`${SEC_ORIGIN}/`)) return false;
  try {
    const u = new URL(url);
    return u.origin === SEC_ORIGIN && u.username === "" && u.password === "";
  } catch {
    return false;
  }
}

function digits(s: string): string {
  return s.replace(/\D/g, "");
}

/** The company's EDGAR filing list. */
export function companyUrl(cik: string): string {
  return `${SEC_ORIGIN}/cgi-bin/browse-edgar?action=getcompany&CIK=${digits(cik)}`;
}

/** A filing's index page from its accession number ("0000950170-24-012345") and the company's CIK. */
export function filingUrl(cik: string, accession: string): string {
  const company = digits(cik).replace(/^0+(?=\d)/, "");
  return `${SEC_ORIGIN}/Archives/edgar/data/${company}/${digits(accession)}/${accession}-index.htm`;
}
