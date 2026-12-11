// A link to SEC only: any other URL is shown as text.
import { isSecUrl } from "@/lib/sec";

export function SecLink({ href, children }: { href: string | null | undefined; children?: React.ReactNode }) {
  if (!isSecUrl(href)) return <span className="break-all">{children ?? href ?? ""}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-sky-700 underline underline-offset-2">
      {children ?? href}
    </a>
  );
}
