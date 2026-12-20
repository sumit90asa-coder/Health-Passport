import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  Laptop,
  Loader2,
  LogOut,
  ShieldCheck,
  Trash2,
  UserPlus,
  X,
} from "lucide-react";
import {
  authApi,
  getCurrentUserEmail,
  type PatientProfile,
  type SessionInfo,
} from "../lib/api";
import { useI18n } from "../i18n/LanguageContext";
import { formatMessage } from "../i18n/translations";
import type { HealthStatus } from "../types/document";

interface PassportModalProps {
  open: boolean;
  onClose: () => void;
  health?: HealthStatus;
  isHealthError: boolean;
  profile?: PatientProfile;
  onAuthChanged?: () => void;
}

type ModalTab = "login" | "register" | "profile" | "sessions";

export function PassportModal({
  open,
  onClose,
  health,
  isHealthError,
  profile,
  onAuthChanged,
}: PassportModalProps) {
  const { t, locale } = useI18n();
  const isAuthenticated = Boolean(profile?.is_authenticated_session);
  const [tab, setTab] = useState<ModalTab>(isAuthenticated ? "profile" : "login");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [copiedId, setCopiedId] = useState(false);

  // Login form state
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  // Register form state
  const [regName, setRegName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [regDob, setRegDob] = useState("");
  const [regBloodGroup, setRegBloodGroup] = useState("");
  const [regPhone, setRegPhone] = useState("");
  const [regAllergies, setRegAllergies] = useState("");
  const [regEmergency, setRegEmergency] = useState("");

  // Profile editor state
  const [profName, setProfName] = useState("");
  const [profDob, setProfDob] = useState("");
  const [profBloodGroup, setProfBloodGroup] = useState("");
  const [profPhone, setProfPhone] = useState("");
  const [profAllergies, setProfAllergies] = useState("");
  const [profEmergency, setProfEmergency] = useState("");

  // Active sessions state
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setNotice(null);
    setTab(isAuthenticated ? "profile" : "login");
    if (profile) {
      setProfName(profile.name ?? "");
      setProfDob(profile.date_of_birth ?? "");
      setProfBloodGroup(profile.blood_group ?? "");
      setProfPhone(profile.phone ?? "");
      setProfAllergies(profile.allergies ?? "");
      setProfEmergency(profile.emergency_contact ?? "");
    }
  }, [open, isAuthenticated, profile]);

  useEffect(() => {
    if (!open || !isAuthenticated || tab !== "sessions") return;
    let active = true;
    setLoadingSessions(true);
    authApi
      .listSessions()
      .then((list) => {
        if (active) setSessions(list);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : t.modal.sessionsLoadError);
      })
      .finally(() => {
        if (active) setLoadingSessions(false);
      });
    return () => {
      active = false;
    };
  }, [open, isAuthenticated, tab, t.modal.sessionsLoadError]);

  if (!open) return null;

  const handleCopyPatientCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedId(true);
      setTimeout(() => setCopiedId(false), 1800);
    } catch {
      // Ignore clipboard failures
    }
  };

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await authApi.login(loginEmail.trim(), loginPassword);
      setLoginPassword("");
      onAuthChanged?.();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : t.modal.signInError);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await authApi.register({
        name: regName.trim(),
        email: regEmail.trim(),
        password: regPassword,
        date_of_birth: regDob.trim() || undefined,
        blood_group: regBloodGroup.trim() || undefined,
        phone: regPhone.trim() || undefined,
        allergies: regAllergies.trim() || undefined,
        emergency_contact: regEmergency.trim() || undefined,
      });
      setRegPassword("");
      onAuthChanged?.();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : t.modal.registerError);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await authApi.updateMe({
        name: profName.trim(),
        date_of_birth: profDob.trim(),
        blood_group: profBloodGroup.trim(),
        phone: profPhone.trim(),
        allergies: profAllergies.trim(),
        emergency_contact: profEmergency.trim(),
      });
      onAuthChanged?.();
      setNotice(t.modal.profileSavedNotice);
    } catch (err) {
      setError(err instanceof Error ? err.message : t.modal.saveProfileError);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevokeSession = async (sessionId: string) => {
    setError(null);
    try {
      await authApi.revokeSession(sessionId);
      setSessions((prev) =>
        prev.map((s) =>
          s.id === sessionId ? { ...s, is_active: false, revoked_at: new Date().toISOString() } : s
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : t.modal.revokeSessionError);
    }
  };

  const handleLogout = async () => {
    setSubmitting(true);
    try {
      await authApi.logout();
      onAuthChanged?.();
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto bg-[#181628]/40 p-2 sm:p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="passport-modal-title"
      onClick={onClose}
    >
      <div className="flex min-h-full items-end justify-center sm:items-center">
        <div
          className="glass-panel relative w-full max-w-lg max-h-[92dvh] overflow-y-auto rounded-[24px] p-4 sm:rounded-[28px] sm:p-6"
          onClick={(e) => e.stopPropagation()}
        >
        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#16171d] text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="passport-modal-title"
                className="text-base font-semibold tracking-tight text-[#16171d]"
              >
                {isAuthenticated ? profile?.name : t.modal.defaultTitle}
              </h2>
              <p className="text-xs text-[#575969]">
                {isAuthenticated
                  ? profile?.email
                  : `${t.modal.localMode} · ${getCurrentUserEmail()}`}
              </p>
            </div>
          </div>

          <button
            type="button"
            aria-label={t.modal.closeAria}
            onClick={onClose}
            className="rounded-full border border-white/70 bg-white/70 p-1.5 text-[#494b5a] transition hover:bg-white hover:text-[#16171d]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Unique Patient ID Banner */}
        {profile?.patient_code && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-white/80 bg-gradient-to-r from-[#ecebff]/85 via-white/90 to-[#fceef1]/85 px-4 py-2.5 text-xs">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70]">
                {t.modal.patientIdLabel}
              </span>
              <p className="font-mono text-sm font-bold tracking-wider text-[#16171d]">
                {profile.patient_code}
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleCopyPatientCode(profile.patient_code)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/80 bg-white px-3 py-1.5 text-xs font-medium text-[#16171d] shadow-2xs transition hover:bg-slate-50"
            >
              {copiedId ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" />
                  {t.modal.copied}
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-[#5b63a6]" />
                  {t.modal.copyId}
                </>
              )}
            </button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="mt-4 flex rounded-full border border-white/80 bg-white/60 p-1 text-xs">
          {!isAuthenticated ? (
            <>
              <button
                type="button"
                onClick={() => {
                  setTab("login");
                  setError(null);
                }}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-full py-1.5 font-semibold transition ${
                  tab === "login"
                    ? "bg-[#16171d] text-white shadow-xs"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                <KeyRound className="h-3.5 w-3.5" />
                {t.modal.tabSignIn}
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab("register");
                  setError(null);
                }}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-full py-1.5 font-semibold transition ${
                  tab === "register"
                    ? "bg-[#16171d] text-white shadow-xs"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                <UserPlus className="h-3.5 w-3.5" />
                {t.modal.tabCreateAccount}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={() => {
                  setTab("profile");
                  setError(null);
                }}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-full py-1.5 font-semibold ${
                  tab === "profile"
                    ? "bg-[#16171d] text-white shadow-xs"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                {t.modal.tabProfile}
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab("sessions");
                  setError(null);
                }}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-full py-1.5 font-semibold ${
                  tab === "sessions"
                    ? "bg-[#16171d] text-white shadow-xs"
                    : "text-[#4e5161] hover:text-[#16171d]"
                }`}
              >
                <Laptop className="h-3.5 w-3.5" />
                {t.modal.tabSessions}
              </button>
            </>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
        )}

        {notice && (
          <div className="mt-3 flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-900">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{notice}</span>
          </div>
        )}

        {/* Login Form */}
        {!isAuthenticated && tab === "login" && (
          <form onSubmit={handleLogin} className="mt-4 space-y-3 text-xs">
            <div>
              <label htmlFor="login-email" className="mb-1 block font-semibold text-[#383a47]">
                {t.modal.emailLabel}
              </label>
              <input
                id="login-email"
                type="email"
                required
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                placeholder={t.modal.emailPlaceholder}
                className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-xs text-[#16171d] focus:border-[#7874b8] focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1 block font-semibold text-[#383a47]">
                {t.modal.passwordLabel}
              </label>
              <input
                id="login-password"
                type="password"
                required
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder={t.modal.passwordPlaceholder}
                className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-xs text-[#16171d] focus:border-[#7874b8] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#16171d] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {t.modal.signInBtn}
            </button>
          </form>
        )}

        {/* Register Form */}
        {!isAuthenticated && tab === "register" && (
          <form onSubmit={handleRegister} className="mt-4 space-y-3 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-name" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.fullNameReq}
                </label>
                <input
                  id="reg-name"
                  type="text"
                  required
                  minLength={2}
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                  placeholder={t.modal.fullNamePlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="reg-email" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.emailReq}
                </label>
                <input
                  id="reg-email"
                  type="email"
                  required
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  placeholder={t.modal.regEmailPlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-password" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.passwordReq}
                </label>
                <input
                  id="reg-password"
                  type="password"
                  required
                  minLength={6}
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  placeholder={t.modal.passwordCreatePlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="reg-dob" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.dobLabel}
                </label>
                <input
                  id="reg-dob"
                  type="date"
                  value={regDob}
                  onChange={(e) => setRegDob(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-blood" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.bloodGroupLabel}
                </label>
                <input
                  id="reg-blood"
                  type="text"
                  value={regBloodGroup}
                  onChange={(e) => setRegBloodGroup(e.target.value)}
                  placeholder={t.modal.bloodPlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="reg-phone" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.phoneLabel}
                </label>
                <input
                  id="reg-phone"
                  type="text"
                  value={regPhone}
                  onChange={(e) => setRegPhone(e.target.value)}
                  placeholder={t.modal.phonePlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-allergies" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.allergiesLabel}
                </label>
                <input
                  id="reg-allergies"
                  type="text"
                  value={regAllergies}
                  onChange={(e) => setRegAllergies(e.target.value)}
                  placeholder={t.modal.allergiesPlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="reg-emergency" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.emergencyLabel}
                </label>
                <input
                  id="reg-emergency"
                  type="text"
                  value={regEmergency}
                  onChange={(e) => setRegEmergency(e.target.value)}
                  placeholder={t.modal.emergencyPlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#16171d] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#272935] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {t.modal.createAccountBtn}
            </button>
          </form>
        )}

        {/* Authenticated Profile Editor */}
        {isAuthenticated && tab === "profile" && (
          <form onSubmit={handleSaveProfile} className="mt-4 space-y-3 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="prof-name" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.fullNameLabel}
                </label>
                <input
                  id="prof-name"
                  type="text"
                  required
                  minLength={2}
                  value={profName}
                  onChange={(e) => setProfName(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="prof-dob" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.dobLabel}
                </label>
                <input
                  id="prof-dob"
                  type="date"
                  value={profDob}
                  onChange={(e) => setProfDob(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="prof-blood" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.bloodGroupLabel}
                </label>
                <input
                  id="prof-blood"
                  type="text"
                  value={profBloodGroup}
                  onChange={(e) => setProfBloodGroup(e.target.value)}
                  placeholder={t.modal.bloodPlaceholder}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="prof-phone" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.phoneLabel}
                </label>
                <input
                  id="prof-phone"
                  type="text"
                  value={profPhone}
                  onChange={(e) => setProfPhone(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="prof-allergies" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.allergiesLabel}
                </label>
                <input
                  id="prof-allergies"
                  type="text"
                  value={profAllergies}
                  onChange={(e) => setProfAllergies(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="prof-emergency" className="mb-1 block font-semibold text-[#383a47]">
                  {t.modal.emergencyLabel}
                </label>
                <input
                  id="prof-emergency"
                  type="text"
                  value={profEmergency}
                  onChange={(e) => setProfEmergency(e.target.value)}
                  className="w-full rounded-xl border border-white/85 bg-white/90 px-3 py-2 text-[#16171d] focus:border-[#7874b8] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <button
                type="button"
                onClick={handleLogout}
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 font-semibold text-rose-800 transition hover:bg-rose-100"
              >
                <LogOut className="h-3.5 w-3.5" />
                {t.modal.signOut}
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#16171d] px-4 py-2 font-semibold text-white transition hover:bg-[#272935] disabled:opacity-60"
              >
                {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {t.modal.saveProfileBtn}
              </button>
            </div>
          </form>
        )}

        {/* Active Sessions Management */}
        {isAuthenticated && tab === "sessions" && (
          <div className="mt-4 space-y-2.5 text-xs">
            {loadingSessions && (
              <p className="py-4 text-center text-[#57596a]">{t.modal.loadingSessions}</p>
            )}
            {!loadingSessions && sessions.length === 0 && (
              <p className="py-4 text-center text-[#57596a]">{t.modal.noSessions}</p>
            )}
            <ul className="max-h-56 space-y-2 overflow-y-auto">
              {sessions.map((s) => (
                <li
                  key={s.id}
                  className="flex items-center justify-between gap-2 rounded-2xl border border-white/85 bg-white/80 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-semibold text-[#16171d]">
                        {s.user_agent || t.modal.defaultAgent}
                      </span>
                      {s.is_current && (
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                          {t.modal.currentSession}
                        </span>
                      )}
                      {!s.is_active && (
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                          {t.modal.revokedSession}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-[11px] text-[#5c5f70]">
                      {formatMessage(t.modal.sessionMeta, {
                        created: new Date(s.created_at).toLocaleString(locale),
                        expires: new Date(s.expires_at).toLocaleDateString(locale),
                      })}
                    </p>
                  </div>

                  {s.is_active && !s.is_current && (
                    <button
                      type="button"
                      onClick={() => handleRevokeSession(s.id)}
                      aria-label={t.modal.revokeSessionAria}
                      className="inline-flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
                    >
                      <Trash2 className="h-3 w-3" />
                      {t.modal.revokeBtn}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Environment & Action Footer */}
        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-white/60 pt-3.5 text-[11px] text-[#545768]">
          <span>
            {t.modal.apiLabel}{" "}
            <strong className="text-[#16171d]">
              {isHealthError ? t.modal.unreachable : health?.status ?? t.modal.checking}
            </strong>
            {" · "}
            {t.modal.dbLabel} <strong className="text-[#16171d]">{health?.database ?? "—"}</strong>
            {" · "}
            <strong className="text-[#16171d]">{health?.environment ?? "development"}</strong>
          </span>

          <button
            type="button"
            onClick={onClose}
            className="min-h-[38px] rounded-xl bg-white/85 px-3 py-1.5 text-xs font-semibold text-[#16171d] shadow-2xs transition hover:bg-white"
          >
            {t.modal.continueBtn}
          </button>
        </div>
      </div>
      </div>
    </div>
  );
}
