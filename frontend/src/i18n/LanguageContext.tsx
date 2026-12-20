import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { LANGUAGE_OPTIONS, type AppLanguage } from "./types";
import { MESSAGES, type Messages } from "./translations";

const LANGUAGE_STORAGE_KEY = "hp_language";
const VALID_CODES = new Set<string>(LANGUAGE_OPTIONS.map((item) => item.code));

export function isAppLanguage(val: string | null | undefined): val is AppLanguage {
  return Boolean(val && VALID_CODES.has(val));
}

export function getStoredLanguage(): AppLanguage {
  try {
    const raw = localStorage.getItem(LANGUAGE_STORAGE_KEY);
    return isAppLanguage(raw) ? raw : "en";
  } catch {
    return "en";
  }
}

export function persistLanguage(lang: AppLanguage): void {
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, lang);
  } catch {
    // Ignore storage errors in restricted environments.
  }
}

interface LanguageContextValue {
  language: AppLanguage;
  setLanguage: (lang: AppLanguage) => void;
  t: Messages;
  locale: string;
  dir: "ltr" | "rtl";
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<AppLanguage>(getStoredLanguage);

  const setLanguage = (next: AppLanguage) => {
    persistLanguage(next);
    setLanguageState(next);
  };

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = language;
      document.documentElement.dir = "ltr";
    }
  }, [language]);

  const value = useMemo<LanguageContextValue>(() => {
    const opt =
      LANGUAGE_OPTIONS.find((item) => item.code === language) ?? LANGUAGE_OPTIONS[0];
    return {
      language,
      setLanguage,
      t: MESSAGES[language],
      locale: opt.locale,
      dir: opt.dir,
    };
  }, [language]);

  return (
    <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
  );
}

/**
 * Access current translations & language switcher.
 * Falls back safely to stored/English messages so isolated component unit tests
 * run seamlessly without requiring a wrapper provider.
 */
export function useI18n(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (ctx) return ctx;

  const fallbackLang = getStoredLanguage();
  const opt =
    LANGUAGE_OPTIONS.find((item) => item.code === fallbackLang) ??
    LANGUAGE_OPTIONS[0];
  return {
    language: fallbackLang,
    setLanguage: persistLanguage,
    t: MESSAGES[fallbackLang],
    locale: opt.locale,
    dir: opt.dir,
  };
}
