import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { FIREBASE_ENABLED } from "@/lib/config";
import { STRINGS } from "@/lib/strings";

/** Interface languages. Fact-check and WhatsApp replies have their own language handling (backend). */
export const UI_LANGUAGES = [
  { code: "en", label: "English", speech: "en-IN" },
  { code: "hi", label: "हिन्दी", speech: "hi-IN" },
  { code: "te", label: "తెలుగు", speech: "te-IN" },
];
const KEY = "ff_ui_lang";

const LangContext = createContext({ lang: "en", setLang: () => {}, t: (k) => k });

/** Fill {name} placeholders. */
function fill(text, vars) {
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (m, name) => (vars[name] !== undefined ? String(vars[name]) : m));
}

export function translate(lang, key, vars) {
  const entry = STRINGS[key];
  if (!entry) return key;
  return fill(entry[lang] || entry.en, vars);
}

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState("en");

  useEffect(() => {
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(KEY) : null;
    if (saved && UI_LANGUAGES.some((l) => l.code === saved)) setLangState(saved);
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined") document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((code) => {
    if (!UI_LANGUAGES.some((l) => l.code === code)) return;
    setLangState(code);
    try {
      window.localStorage.setItem(KEY, code);
    } catch {
      /* private mode: the choice lasts for this visit */
    }
    // Keep the choice with the person's profile, so it follows them to other devices.
    if (FIREBASE_ENABLED) import("@/lib/firebase").then((f) => f.saveProfile({ language: code })).catch(() => {});
  }, []);

  const t = useCallback((key, vars) => translate(lang, key, vars), [lang]);
  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);
export const useT = () => useContext(LangContext).t;

/** The language switch (navbar and settings). */
export function LanguageSwitch({ className = "" }) {
  const { lang, setLang, t } = useLang();
  return (
    <label className={`flex items-center ${className}`}>
      <span className="sr-only">{t("lang.label")}</span>
      <select
        value={lang}
        onChange={(e) => setLang(e.target.value)}
        className="rounded-md border border-subtle bg-card px-1.5 py-1 text-[12px] text-primary focus:border-active focus:outline-none"
        aria-label={t("lang.label")}
      >
        {UI_LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  );
}
