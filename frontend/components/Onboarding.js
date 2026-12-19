import { useCallback, useEffect, useRef, useState } from "react";
import { CheckSquare, Mail, MessageCircle, Newspaper, Search, X } from "lucide-react";

import { startDemoGuide } from "@/components/DemoGuide";
import { useAuth } from "@/lib/auth";
import { LanguageSwitch, useLang } from "@/lib/i18n";

const KEY = "ff_onboarded_v1";
const EVENT = "ff-replay-onboarding";
const STEPS = [
  { icon: Search, title: "onb.1.title", body: "onb.1.body" },
  { icon: Mail, title: "onb.2.title", body: "onb.2.body" },
  { icon: CheckSquare, title: "onb.3.title", body: "onb.3.body" },
  { icon: Newspaper, title: "onb.4.title", body: "onb.4.body" },
  { icon: MessageCircle, title: "onb.5.title", body: "onb.5.body" },
];

/** Settings calls this to show the tour again. */
export function replayOnboarding() {
  window.dispatchEvent(new Event(EVENT));
}

/** A five-step welcome shown once after the first sign-in; the language can be chosen on the first step. */
export default function Onboarding() {
  const { status } = useAuth();
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);
  const dialog = useRef(null);

  useEffect(() => {
    if (status !== "signed_in") return;
    try {
      if (!window.localStorage.getItem(KEY)) setOpen(true);
    } catch {
      /* private mode: no tour */
    }
  }, [status]);

  useEffect(() => {
    const show = () => {
      setStep(0);
      setOpen(true);
    };
    window.addEventListener(EVENT, show);
    return () => window.removeEventListener(EVENT, show);
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    let first = false;
    try {
      first = !window.localStorage.getItem(KEY);
      window.localStorage.setItem(KEY, new Date().toISOString());
    } catch {
      /* private mode */
    }
    if (first) startDemoGuide(); // a new visitor goes straight into the guided demo
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    dialog.current?.focus();
    const esc = (e) => e.key === "Escape" && close();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [open, close]);

  if (!open) return null;
  const s = STEPS[step];
  const Icon = s.icon;
  const last = step === STEPS.length - 1;

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-3">
      <div
        ref={dialog}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="onb-title"
        className="w-full max-w-md rounded-lg border border-active bg-card p-5 outline-none"
      >
        <div className="flex items-center justify-between gap-2">
          <p className="mono text-[11px] uppercase tracking-wide text-muted">
            {t("onb.step", { n: step + 1, total: STEPS.length })}
          </p>
          <button type="button" onClick={close} aria-label={t("onb.skip")} className="text-muted hover:text-primary">
            <X size={18} />
          </button>
        </div>
        {step === 0 && (
          <div className="mt-2 flex items-center justify-between gap-2">
            <h2 className="font-display text-[18px] font-bold text-primary">{t("onb.title")}</h2>
            <LanguageSwitch />
          </div>
        )}
        <div className="mt-4 flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-red/40 bg-red/10 text-red">
            <Icon size={20} aria-hidden="true" />
          </span>
          <div>
            <h3 id="onb-title" className="text-[15.5px] font-semibold text-primary">
              {t(s.title)}
            </h3>
            <p className="mt-1 text-[14px] leading-relaxed text-secondary">{t(s.body)}</p>
          </div>
        </div>
        <div className="mt-5 flex items-center justify-between gap-2">
          <div className="flex gap-1.5" aria-hidden="true">
            {STEPS.map((_, i) => (
              <span key={i} className={`h-1.5 w-5 rounded-full ${i === step ? "bg-red" : "bg-hover"}`} />
            ))}
          </div>
          <div className="flex gap-2">
            {step > 0 ? (
              <button type="button" onClick={() => setStep(step - 1)} className="btn-ghost !px-3 !py-1.5 !text-[13px]">
                {t("onb.back")}
              </button>
            ) : (
              <button type="button" onClick={close} className="btn-ghost !px-3 !py-1.5 !text-[13px]">
                {t("onb.skip")}
              </button>
            )}
            <button
              type="button"
              onClick={() => (last ? close() : setStep(step + 1))}
              className="btn-red !px-4 !py-1.5 !text-[13px]"
            >
              {last ? t("onb.done") : t("onb.next")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
