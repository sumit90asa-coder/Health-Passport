import { ReactNode, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, UserCheck } from "lucide-react";
import { useHealth } from "../hooks/useDocuments";
import { getCurrentUserEmail, setCurrentUserEmail } from "../lib/api";

export function AppLayout({ children }: { children: ReactNode }) {
  const { data: health, isError } = useHealth();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [userEmail, setUserEmail] = useState(getCurrentUserEmail);

  const handleSwitchUser = (nextEmail: string) => {
    setCurrentUserEmail(nextEmail);
    setUserEmail(getCurrentUserEmail());
    queryClient.invalidateQueries();
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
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

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <nav className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
              <Link
                to="/"
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  location.pathname === "/"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                My Records
              </Link>
              <Link
                to="/shared"
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  location.pathname.startsWith("/shared")
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Shared with me
              </Link>
            </nav>

            <div className="flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5 text-slate-500" />
              <select
                aria-label="Acting as user"
                value={
                  [
                    "demo.patient@example.invalid",
                    "dr.rao@clinic.example",
                    "uninvited@clinic.example",
                  ].includes(userEmail)
                    ? userEmail
                    : "custom"
                }
                onChange={(e) => {
                  if (e.target.value !== "custom") handleSwitchUser(e.target.value);
                }}
                className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700"
              >
                <option value="demo.patient@example.invalid">Patient (demo.patient)</option>
                <option value="dr.rao@clinic.example">Clinician (dr.rao)</option>
                <option value="uninvited@clinic.example">Other (uninvited)</option>
              </select>
            </div>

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
