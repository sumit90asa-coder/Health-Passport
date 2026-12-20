import { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { useHealth } from "../hooks/useDocuments";

export function AppLayout({ children }: { children: ReactNode }) {
  const { data: health, isError } = useHealth();

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `rounded-md px-3 py-1.5 text-sm font-medium transition ${
      isActive
        ? "bg-health-50 text-health-700"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-health-600 text-white">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-semibold tracking-tight text-slate-900">
                  Health Passport
                </h1>
                <p className="text-xs text-slate-500">
                  Evidence-driven medical document workspace
                </p>
              </div>
            </div>

            <nav aria-label="Main navigation" className="flex items-center gap-1">
              <NavLink to="/" end className={navClass}>
                Documents
              </NavLink>
              <NavLink to="/timeline" className={navClass}>
                Timeline
              </NavLink>
              <NavLink to="/ask" className={navClass}>
                Ask
              </NavLink>
            </nav>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium ${
                isError || health?.status === "degraded"
                  ? "border-amber-200 bg-amber-50 text-amber-800"
                  : health?.status === "ok"
                    ? "border-health-100 bg-health-50 text-health-700"
                    : "border-slate-200 bg-slate-100 text-slate-600"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  isError || health?.status === "degraded"
                    ? "bg-amber-500"
                    : health?.status === "ok"
                      ? "bg-health-600"
                      : "bg-slate-400"
                }`}
              />
              {isError
                ? "API unreachable"
                : health?.status === "ok"
                  ? "API connected"
                  : health?.status === "degraded"
                    ? "API degraded"
                    : "Checking API"}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-3 text-xs text-slate-500 sm:px-6">
          Synthetic data prototype · Document understanding only — not diagnostic or treatment advice.
        </div>
      </footer>
    </div>
  );
}
