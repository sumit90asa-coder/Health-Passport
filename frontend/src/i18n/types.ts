export type AppLanguage = "en" | "hi" | "mr" | "sd" | "kn";

export interface LanguageOption {
  code: AppLanguage;
  nativeLabel: string;
  englishLabel: string;
  locale: string;
  dir: "ltr" | "rtl";
}

export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { code: "en", nativeLabel: "English", englishLabel: "English", locale: "en-IN", dir: "ltr" },
  { code: "hi", nativeLabel: "हिन्दी", englishLabel: "Hindi", locale: "hi-IN", dir: "ltr" },
  { code: "mr", nativeLabel: "मराठी", englishLabel: "Marathi", locale: "mr-IN", dir: "ltr" },
  { code: "sd", nativeLabel: "سنڌي", englishLabel: "Sindhi", locale: "sd-IN", dir: "ltr" },
  { code: "kn", nativeLabel: "ಕನ್ನಡ", englishLabel: "Kannada", locale: "kn-IN", dir: "ltr" },
];
