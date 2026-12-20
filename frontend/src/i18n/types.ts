export type AppLanguage = "en" | "hi" | "mr";

export interface LanguageOption {
  code: AppLanguage;
  nativeLabel: string;
  englishLabel: string;
  locale: string;
}

export const LANGUAGE_OPTIONS: LanguageOption[] = [
  {
    code: "en",
    nativeLabel: "English",
    englishLabel: "English",
    locale: "en-IN",
  },
  {
    code: "hi",
    nativeLabel: "हिंदी",
    englishLabel: "Hindi",
    locale: "hi-IN",
  },
  {
    code: "mr",
    nativeLabel: "मराठी",
    englishLabel: "Marathi",
    locale: "mr-IN",
  },
];
