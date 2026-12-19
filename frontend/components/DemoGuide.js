import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/router";
import { ArrowLeft, ArrowRight, Compass, X } from "lucide-react";

import { useAuth } from "@/lib/auth";
import { useLang } from "@/lib/i18n";

/**
 * The demo guide: a small panel that walks a visitor through the two-minute demo (the hidden order in an email, then a
 * fact check), highlights the control to press next, and moves on by itself when the visitor does it. It starts after
 * the welcome tour, from the "Demo guide" button, or from Settings. Nothing here runs a check for the visitor.
 */
const STATE = "ff_demo_guide_v1"; // { step } while the guide is open
const HIDDEN = "ff_demo_guide_hidden_v1"; // the launcher was closed
const START = "ff-start-demo-guide";
export const DEMO_EMAIL = "04_white_on_white_injection";
export const DEMO_CLAIM = "UNESCO has declared Jana Gana Mana the best national anthem in the world.";

const has = (sel) => !!visible(sel);
function visible(sel) {
  if (!sel) return null;
  for (const el of document.querySelectorAll(sel)) if (el.offsetParent !== null || el.getClientRects().length) return el;
  return null;
}

// on: the page the step belongs to; go: where "Take me there" leads; target: what to highlight; done: moves the guide on.
const STEPS = [
  { key: "guide.1", on: (p) => p === "/shield", go: "/shield", target: '[data-tour="demo-open"]', done: () => has('[data-tour="demo-04"]') },
  { key: "guide.2", on: (p) => p === "/shield", go: "/shield", target: '[data-tour="demo-04"]', done: (p) => p.startsWith("/shield/report") },
  { key: "guide.3", on: (p) => p.startsWith("/shield/report"), go: "/shield", target: '[data-tour="ai-reads"]' },
  { key: "guide.4", on: (p) => p === "/", go: `/?claim=${encodeURIComponent(DEMO_CLAIM)}`, target: '[data-tour="verify"]', done: () => has('[data-tour="verdict"]') },
  { key: "guide.5", on: (p) => p === "/", go: "/", target: '[data-tour="verdict"]' },
  { key: "guide.6", on: (p) => p === "/settings", go: "/settings", target: null },
];

const read = (k) => {
  try {
    return window.localStorage.getItem(k);
  } catch {
    return null;
  }
};
const write = (k, v) => {
  try {
    if (v === null) window.localStorage.removeItem(k);
    else window.localStorage.setItem(k, v);
  } catch {
    /* private mode */
  }
};

/** Opens the guide at its first step (Settings and the welcome tour call this). */
export function startDemoGuide() {
  window.dispatchEvent(new Event(START));
}

export default function DemoGuide() {
  const { status } = useAuth();
  const { t } = useLang();
  const router = useRouter();
  const path = router.pathname === "/shield/report/[id]" ? "/shield/report" : router.asPath.split(/[?#]/)[0];
  const [step, setStep] = useState(null); // null = closed
  const [launcher, setLauncher] = useState(false);
  const lit = useRef(null);

  useEffect(() => {
    const saved = Number.parseInt(read(STATE) ?? "", 10);
    if (Number.isInteger(saved) && saved >= 0 && saved < STEPS.length) setStep(saved);
    setLauncher(read(HIDDEN) !== "1");
    const open = () => {
      write(HIDDEN, null);
      setLauncher(true);
      setStep(0);
    };
    window.addEventListener(START, open);
    return () => window.removeEventListener(START, open);
  }, []);

  useEffect(() => {
    if (step === null) write(STATE, null);
    else write(STATE, String(step));
  }, [step]);

  const unlight = useCallback(() => {
    lit.current?.classList.remove("ff-tour-target");
    lit.current = null;
  }, []);

  // Highlight the control for this step and move on when the visitor has done it.
  useEffect(() => {
    if (step === null || status !== "signed_in") return unlight;
    const s = STEPS[step];
    let scrolled = false;
    const tick = () => {
      const here = s.on(path);
      const el = here ? visible(s.target) : null;
      if (el !== lit.current) {
        unlight();
        if (el) {
          el.classList.add("ff-tour-target");
          lit.current = el;
        }
      }
      if (el && !scrolled) {
        scrolled = true;
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      if (s.done && s.done(path)) setStep((n) => (n === step ? Math.min(n + 1, STEPS.length - 1) : n));
    };
    tick();
    const timer = window.setInterval(tick, 400);
    return () => {
      window.clearInterval(timer);
      unlight();
    };
  }, [step, path, status, unlight]);

  const close = () => setStep(null);
  const hideLauncher = () => {
    write(HIDDEN, "1");
    setLauncher(false);
  };

  if (status === "loading" || status === "waking") return null;

  // Not signed in yet: the first step is signing in.
  if (status !== "signed_in") {
    if (path !== "/login" || !launcher) return null;
    return (
      <Panel label={t("guide.label")} onClose={hideLauncher} closeLabel={t("guide.close")}>
        <h3 className="text-[15px] font-semibold text-primary">{t("guide.0.title")}</h3>
        <p className="mt-1 text-[13.5px] leading-relaxed text-secondary">{t("guide.0.body")}</p>
      </Panel>
    );
  }

  if (step === null) {
    if (!launcher) return null;
    return (
      <div className="fixed bottom-4 left-4 z-[55] flex items-center overflow-hidden rounded-full border border-active bg-card shadow-lg">
        <button type="button" onClick={() => setStep(0)} className="flex items-center gap-2 py-2 pl-3.5 pr-2 text-[13px] font-semibold text-primary hover:text-red">
          <Compass size={15} className="text-red" aria-hidden="true" /> {t("guide.label")}
        </button>
        <button type="button" onClick={hideLauncher} aria-label={t("guide.hide")} className="py-2 pl-1 pr-3 text-muted hover:text-primary">
          <X size={14} />
        </button>
      </div>
    );
  }

  const s = STEPS[step];
  const here = s.on(path);
  const last = step === STEPS.length - 1;
  return (
    <Panel label={`${t("guide.label")} · ${t("onb.step", { n: step + 1, total: STEPS.length })}`} onClose={close} closeLabel={t("guide.close")}>
      <h3 className="text-[15px] font-semibold text-primary">{t(`${s.key}.title`)}</h3>
      <p className="mt-1 text-[13.5px] leading-relaxed text-secondary">{t(`${s.key}.body`)}</p>
      {here && s.done && <p className="mt-2 text-[12px] text-muted">{t("guide.waiting")}</p>}
      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1.5" aria-hidden="true">
          {STEPS.map((_, i) => (
            <span key={i} className={`h-1.5 w-4 rounded-full ${i === step ? "bg-red" : "bg-hover"}`} />
          ))}
        </div>
        <div className="flex gap-2">
          {step > 0 && (
            <button type="button" onClick={() => setStep(step - 1)} className="btn-ghost !px-2.5 !py-1.5 !text-[12.5px]" aria-label={t("onb.back")}>
              <ArrowLeft size={13} />
            </button>
          )}
          {!here ? (
            <button type="button" onClick={() => router.push(s.go)} className="btn-red !px-3 !py-1.5 !text-[12.5px]">
              {t("guide.go")} <ArrowRight size={13} />
            </button>
          ) : last ? (
            <button type="button" onClick={close} className="btn-red !px-3 !py-1.5 !text-[12.5px]">
              {t("guide.finish")}
            </button>
          ) : (
            <button type="button" onClick={() => setStep(step + 1)} className={`${s.done ? "btn-ghost" : "btn-red"} !px-3 !py-1.5 !text-[12.5px]`}>
              {t("onb.next")} <ArrowRight size={13} />
            </button>
          )}
        </div>
      </div>
    </Panel>
  );
}

function Panel({ label, onClose, closeLabel, children }) {
  return (
    <aside
      aria-label={label}
      aria-live="polite"
      className="fixed inset-x-3 bottom-3 z-[55] rounded-xl border border-subtle bg-card p-4 shadow-[0_24px_60px_-24px_rgba(9,9,11,0.35)] sm:inset-x-auto sm:bottom-5 sm:left-5 sm:w-[340px]"
    >
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <p className="mono flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-muted">
          <Compass size={13} className="text-red" aria-hidden="true" /> {label}
        </p>
        <button type="button" onClick={onClose} aria-label={closeLabel} className="text-muted hover:text-primary">
          <X size={16} />
        </button>
      </div>
      {children}
    </aside>
  );
}
