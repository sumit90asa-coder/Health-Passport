import { ReactNode, useMemo, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Globe, LogOut, UserCheck } from "lucide-react";
import { useCurrentProfile, useHealth } from "../hooks/useDocuments";
import { authApi, getCurrentUserEmail, setCurrentUserEmail } from "../lib/api";
import { useI18n } from "../i18n/LanguageContext";
import { LANGUAGE_OPTIONS, type AppLanguage } from "../i18n/types";
import { BrandMark } from "../components/BrandMark";
import { PassportModal } from "../components/PassportModal";
import { AuraSelect, type AuraSelectOption } from "../components/AuraSelect";

export function AppLayout({ children }: { children: ReactNode }) {
  const { data: health, isError } = useHealth();
  const { data: profile } = useCurrentProfile();
  const queryClient = useQueryClient();
  const { language, setLanguage, t } = useI18n();
  const [userEmail, setUserEmail] = useState(getCurrentUserEmail);
  const [modalOpen, setModalOpen] = useState(false);

  const userRoleOptions = useMemo<AuraSelectOption[]>(
    () => [
      {
        value: "demo.patient@example.invalid",
        label: t.nav.rolePatientLabel,
        description: t.nav.rolePatientDesc,
      },
      {
        value: "dr.rao@clinic.example",
        label: t.nav.roleClinicianLabel,
        description: t.nav.roleClinicianDesc,
      },
      {
        value: "uninvited@clinic.example",
        label: t.nav.roleOtherLabel,
        description: t.nav.roleOtherDesc,
      },
    ],
    [t]
  );

  const languageSelectOptions = useMemo<AuraSelectOption<AppLanguage>[]>(
    () =>
      LANGUAGE_OPTIONS.map((opt) => ({
        value: opt.code,
        label: opt.nativeLabel,
        description: opt.englishLabel !== opt.nativeLabel ? opt.englishLabel : undefined,
      })),
    []
  );

  const isAuthenticated = Boolean(profile?.is_authenticated_session);

  const handleSwitchUser = (nextEmail: string) => {
    setCurrentUserEmail(nextEmail);
    setUserEmail(getCurrentUserEmail());
    queryClient.invalidateQueries();
  };

  const handleAuthChanged = () => {
    setUserEmail(getCurrentUserEmail());
    queryClient.invalidateQueries();
  };

  const handleQuickLogout = async () => {
    await authApi.logout();
    handleAuthChanged();
  };

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `flex-1 md:flex-initial text-center whitespace-nowrap rounded-full px-2 py-2 text-[11.5px] font-medium transition-all sm:px-3 sm:text-[13px] md:py-1.5 ${
      isActive
        ? "bg-white text-[#16171d] shadow-[0_4px_14px_-4px_rgba(24,25,36,0.22)]"
        : "text-[#2b2d3b] hover:bg-white/45 hover:text-[#16171d]"
    }`;

  return (
    <div className="aura-page-canvas relative min-h-screen text-[#16171d]">
      {/* Ambient subtle noise grain */}
      <div className="aura-grain pointer-events-none fixed inset-0 z-0 opacity-35" />

      <header className="relative z-50 pt-2.5 sm:pt-3">
        <div className="mx-auto max-w-7xl px-3 sm:px-6">
          <div className="glass-panel-soft flex flex-wrap items-center justify-between gap-2 rounded-2xl px-3 py-2.5 sm:gap-3 sm:px-5">
            {/* Brand identity */}
            <Link to="/" className="group flex min-w-0 items-center gap-2 sm:gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-white/80 text-[#16171d] shadow-xs transition group-hover:scale-105">
                <BrandMark className="h-4.5 w-4.5" />
              </div>
              <div className="min-w-0">
                <h1 className="truncate text-sm font-semibold tracking-[-0.03em] text-[#16171d] sm:text-[15px]">
                  {t.nav.brandName}
                </h1>
                <p className="hidden text-[11px] text-[#57596a] sm:block">
                  {t.nav.brandTagline}
                </p>
              </div>
            </Link>

            {/* Quick auth action shown inline on mobile top row */}
            <div className="flex items-center gap-1.5 md:hidden">
              {isAuthenticated && profile ? (
                <>
                  <button
                    type="button"
                    onClick={() => setModalOpen(true)}
                    className="inline-flex h-8 max-w-[170px] items-center gap-1.5 rounded-xl border border-white/85 bg-white/90 px-2.5 text-xs font-semibold text-[#16171d] shadow-2xs transition hover:bg-white"
                  >
                    <span className="truncate">{profile.name}</span>
                    <span className="shrink-0 rounded-md bg-[#ecebff] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#3f4482]">
                      {profile.patient_code}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={handleQuickLogout}
                    aria-label={t.nav.signOut}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-white/80 bg-white/75 text-[#3b3d4a] transition hover:bg-white hover:text-[#16171d]"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  className="inline-flex h-8 items-center rounded-xl bg-white px-3 text-xs font-semibold text-[#16171d] shadow-[0_6px_18px_-6px_rgba(22,23,29,0.2)] transition hover:bg-white/90"
                >
                  {t.nav.signIn}
                </button>
              )}
            </div>

            {/* Centered floating pill navigation (single scrollable row on mobile) */}
            <nav
              aria-label="Main navigation"
              className="glass-pill-nav no-scrollbar order-3 flex w-full items-center gap-1 overflow-x-auto rounded-full p-1 lg:order-2 lg:w-auto"
            >
              <NavLink to="/" end className={navClass}>
                {t.nav.documents}
              </NavLink>
              <NavLink to="/timeline" className={navClass}>
                {t.nav.timeline}
              </NavLink>
              <NavLink to="/ask" className={navClass}>
                {t.nav.ask}
              </NavLink>
              <NavLink to="/shared" className={navClass}>
                {t.nav.sharedWithMe}
              </NavLink>
            </nav>

            {/* Right controls: language switcher + identity switcher + desktop auth actions */}
            <div className="order-2 flex w-full items-center justify-between gap-2 md:w-auto md:justify-end lg:order-3">
              <AuraSelect<AppLanguage>
                id="language-switcher"
                ariaLabel={t.nav.languageLabel}
                value={language}
                options={languageSelectOptions}
                onChange={setLanguage}
                icon={<Globe className="h-3.5 w-3.5" />}
                menuAlign="left"
                nativeSelectForTest
                className="min-w-0 flex-1 sm:flex-none sm:min-w-[116px]"
              />

              {isAuthenticated && profile ? (
                <div className="hidden items-center gap-2 md:flex">
                  <button
                    type="button"
                    onClick={() => setModalOpen(true)}
                    className="inline-flex h-8 items-center gap-2 rounded-xl border border-white/85 bg-white/90 px-3 text-xs font-semibold text-[#16171d] shadow-2xs transition hover:bg-white"
                  >
                    <UserCheck className="h-3.5 w-3.5 text-[#5b63a6]" />
                    <span className="max-w-[110px] truncate">{profile.name}</span>
                    <span className="rounded-md bg-[#ecebff] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#3f4482]">
                      {profile.patient_code}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={handleQuickLogout}
                    aria-label={t.nav.signOut}
                    className="inline-flex h-8 items-center gap-1 rounded-xl border border-white/80 bg-white/75 px-3 text-xs font-medium text-[#3b3d4a] transition hover:bg-white hover:text-[#16171d]"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span>{t.nav.signOut}</span>
                  </button>
                </div>
              ) : (
                <>
                  <AuraSelect
                    ariaLabel={t.nav.actingAs}
                    value={
                      userRoleOptions.some((o) => o.value === userEmail)
                        ? userEmail
                        : "demo.patient@example.invalid"
                    }
                    options={userRoleOptions}
                    onChange={handleSwitchUser}
                    icon={<UserCheck className="h-3.5 w-3.5" />}
                    menuAlign="right"
                    className="min-w-0 flex-[1.5] sm:flex-none sm:min-w-[180px]"
                  />

                  <button
                    type="button"
                    onClick={() => setModalOpen(true)}
                    className="hidden h-8 items-center rounded-xl bg-white px-3.5 text-xs font-semibold text-[#16171d] shadow-[0_6px_18px_-6px_rgba(22,23,29,0.2)] transition hover:bg-white/90 md:inline-flex"
                  >
                    {t.nav.signIn}
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-7xl px-3 py-4 sm:px-6 sm:py-6">{children}</main>

      <footer className="relative z-10 pb-8 pt-4">
        <div className="mx-auto max-w-7xl px-3 sm:px-6">
          <div className="glass-panel-soft flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3 text-[11px] text-[#4f5161] sm:px-5 sm:text-xs">
            <span>{t.nav.footerLeft}</span>
            <span className="font-medium text-[#2f3140]">
              {t.nav.footerRight}
            </span>
          </div>
        </div>
      </footer>

      <PassportModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        health={health}
        isHealthError={isError}
        profile={profile}
        onAuthChanged={handleAuthChanged}
      />
    </div>
  );
}
