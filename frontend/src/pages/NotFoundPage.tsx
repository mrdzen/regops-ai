import { Link } from "react-router";

export function NotFoundPage({ what = "page" }: { what?: string }) {
  return (
    <div className="space-y-2" data-testid="not-found">
      <h1 className="text-xl font-semibold">Not found</h1>
      <p className="text-sm text-slate-600">This {what} does not exist.</p>
      <Link to="/" className="text-sm text-sky-700 underline underline-offset-2">
        Back to the cases
      </Link>
    </div>
  );
}
