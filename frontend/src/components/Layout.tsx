import { NavLink, Outlet, useLocation } from "react-router";
import { ErrorBoundary } from "./ErrorBoundary";
import { cn } from "@/lib/utils";

function Tab({ to, children }: { to: string; children: string }) {
  return (
    <NavLink
      to={to}
      end
      className={({ isActive }) =>
        cn("rounded-md px-3 py-1.5 text-sm", isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100")
      }
    >
      {children}
    </NavLink>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-6 py-3">
          <NavLink to="/" className="font-semibold tracking-tight">
            RegOps AI
          </NavLink>
          <nav className="flex gap-1">
            <Tab to="/">Cases</Tab>
            <Tab to="/benchmarks">Benchmarks</Tab>
          </nav>
          <p className="ml-auto hidden text-xs text-slate-500 md:block">
            Did a company correct a reported number, as known on a given date? Answers from SEC filings.
          </p>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-6">
        <ErrorBoundary key={pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>
      <footer className="border-t border-slate-200 bg-white">
        <p className="mx-auto max-w-7xl px-6 py-3 text-xs text-slate-500">
          This site sets one strictly necessary cookie, a signed visitor id, to list your own runs and to apply rate
          limits. No tracking, no analytics. Not investment advice.
        </p>
      </footer>
    </div>
  );
}
