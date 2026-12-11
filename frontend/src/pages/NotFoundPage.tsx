import { Link } from "react-router";
import { cn, LINK } from "@/lib/utils";

export function NotFoundPage({ what = "page" }: { what?: string }) {
  return (
    <div className="space-y-2" data-testid="not-found">
      <h1 className="text-xl font-semibold">Not found</h1>
      <p className="text-sm text-slate-600">This {what} does not exist.</p>
      <Link to="/" className={cn("text-sm", LINK)}>
        Back to the cases
      </Link>
    </div>
  );
}
