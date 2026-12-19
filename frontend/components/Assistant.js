import { AnimatePresence, motion, useMotionValue } from "framer-motion";
import { ArrowUp, Loader2, Mic, X } from "lucide-react";
import { useRouter } from "next/router";
import { useCallback, useEffect, useRef, useState } from "react";

import { startDemoGuide } from "@/components/DemoGuide";
import { OPEN_ASSISTANT } from "@/components/Features";
import { api, getHistory, getMailStatus, getNeedsYou, syncMail } from "@/lib/api";
import { signInUrl, useAuth } from "@/lib/auth";
import { useLang } from "@/lib/i18n";
import { runDemoEmail } from "@/lib/shieldApi";

/**
 * Flo, the floating helper. Drag it anywhere; it remembers the spot. The person types or says what they want, the
 * backend (/api/assistant) answers with a short reply and actions from a fixed menu, and Flo carries them out with the
 * site's own calls: open a page, start a check, run a demo email, change the language, start the demo guide, fetch
 * new mail. It never approves or sends anything; those stay buttons the person presses.
 */
const POS = "ff_flo_pos_v1";
const SIZE = 56;
const SPEECH_LANG = { en: "en-IN", hi: "hi-IN", te: "te-IN" };
const CHIPS = ["flo.chip.demo", "flo.chip.check", "flo.chip.needs", "flo.chip.lang"];

/** The face: a soft red blob with eyes that blink and look where you point. */
export function FloFace({ size = SIZE, look = { x: 0, y: 0 }, thinking = false }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <defs>
        <radialGradient id="flo-body" cx="35%" cy="28%" r="80%">
          <stop offset="0%" stopColor="#ff6b6b" />
          <stop offset="60%" stopColor="#e11d2e" />
          <stop offset="100%" stopColor="#b4121f" />
        </radialGradient>
      </defs>
      <path d="M32 4c15 0 27 10 27 26S48 60 32 60 5 46 5 30 17 4 32 4z" fill="url(#flo-body)" />
      <ellipse cx="22" cy="16" rx="8" ry="4.5" fill="#fff" opacity="0.28" transform="rotate(-20 22 16)" />
      <g transform={`translate(${look.x * 2.2} ${look.y * 1.8})`}>
        <g className="flo-eyes">
          <ellipse cx="24" cy="30" rx="5" ry="6.4" fill="#fff" />
          <ellipse cx="40" cy="30" rx="5" ry="6.4" fill="#fff" />
          <circle cx={24 + look.x * 1.4} cy={31 + look.y * 1.4} r="2.8" fill="#18181b" />
          <circle cx={40 + look.x * 1.4} cy={31 + look.y * 1.4} r="2.8" fill="#18181b" />
        </g>
        {thinking ? (
          <circle cx="32" cy="43" r="2.4" fill="#fff" opacity="0.9" />
        ) : (
          <path d="M27 41.5c2.8 2.6 7.2 2.6 10 0" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" fill="none" />
        )}
        <ellipse cx="17.5" cy="39" rx="3" ry="1.8" fill="#ff9aa2" opacity="0.6" />
        <ellipse cx="46.5" cy="39" rx="3" ry="1.8" fill="#ff9aa2" opacity="0.6" />
      </g>
    </svg>
  );
}

function readPos() {
  try {
    const p = JSON.parse(window.localStorage.getItem(POS) || "null");
    if (p && Number.isFinite(p.x) && Number.isFinite(p.y)) return p;
  } catch {
    /* private mode */
  }
  return null;
}

export default function Assistant() {
  const router = useRouter();
  const { status, user } = useAuth();
  const { lang, setLang, t } = useLang();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState([]);
  const [listening, setListening] = useState(false);
  const [look, setLook] = useState({ x: 0, y: 0 });
  const [side, setSide] = useState({ right: true, below: false });
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const dragged = useRef(false);
  const launcher = useRef(null);
  const list = useRef(null);
  const field = useRef(null);
  const speech = useRef(null);

  // Start where the person left Flo, inside the window.
  useEffect(() => {
    const place = () => {
      const p = readPos();
      const maxX = window.innerWidth - SIZE - 16;
      const maxY = window.innerHeight - SIZE - 16;
      x.set(Math.min(Math.max(p ? p.x : maxX, 16), maxX));
      y.set(Math.min(Math.max(p ? p.y : maxY - 8, 72), maxY));
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [x, y]);

  // The eyes follow the pointer a little.
  useEffect(() => {
    const move = (e) => {
      const r = launcher.current?.getBoundingClientRect();
      if (!r) return;
      const dx = e.clientX - (r.left + r.width / 2);
      const dy = e.clientY - (r.top + r.height / 2);
      const d = Math.hypot(dx, dy) || 1;
      setLook({ x: dx / Math.max(d, 160), y: dy / Math.max(d, 160) });
    };
    window.addEventListener("pointermove", move);
    return () => window.removeEventListener("pointermove", move);
  }, []);

  const show = useCallback(() => {
    const r = launcher.current?.getBoundingClientRect();
    if (r) setSide({ right: r.left + r.width / 2 > window.innerWidth / 2, below: r.top < window.innerHeight / 2 });
    setOpen(true);
  }, []);

  useEffect(() => {
    window.addEventListener(OPEN_ASSISTANT, show);
    return () => window.removeEventListener(OPEN_ASSISTANT, show);
  }, [show]);

  useEffect(() => {
    if (!open) return undefined;
    setTimeout(() => field.current?.focus(), 150);
    const esc = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [open]);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  const context = useCallback(async () => {
    const [mail, needs, history] = await Promise.allSettled([getMailStatus(), getNeedsYou(), getHistory(3)]);
    return {
      page: router.asPath.split("?")[0],
      interface_language: lang,
      gmail_connected: mail.status === "fulfilled" ? Boolean(mail.value?.connected) : null,
      needs_you: needs.status === "fulfilled" ? needs.value?.total ?? null : null,
      recent_checks: history.status === "fulfilled" ? (history.value?.items || []).map((c) => `${c.verdict || c.status}: ${String(c.claim).slice(0, 140)}`) : [],
    };
  }, [router.asPath, lang]);

  const act = useCallback(
    async (a) => {
      switch (a.type) {
        case "navigate":
          await router.push(a.path);
          return t("flo.did.open");
        case "verify_claim":
          await router.push(`/?claim=${encodeURIComponent(a.text)}&auto=true`);
          return t("flo.did.check");
        case "run_demo": {
          const res = await runDemoEmail(a.name, { mode: "rules" });
          if (res?.email_id) await router.push(`/shield/report/${res.email_id}`);
          return t("flo.did.demo");
        }
        case "set_language":
          setLang(a.language);
          return null;
        case "start_guide":
          startDemoGuide();
          return t("flo.did.guide");
        case "sync_mail":
          await syncMail();
          return t("flo.did.sync");
        default:
          return null;
      }
    },
    [router, setLang, t],
  );

  const send = useCallback(
    async (text) => {
      const said = text.trim();
      if (!said || busy) return;
      const next = [...messages, { role: "user", content: said }];
      setMessages(next);
      setInput("");
      setBusy(true);
      try {
        const { data } = await api("/api/assistant", {
          method: "POST",
          body: JSON.stringify({ messages: next.filter((m) => m.role !== "note").slice(-10).map(({ role, content }) => ({ role, content })), context: await context() }),
        });
        setMessages((m) => [...m, { role: "assistant", content: data.reply }]);
        for (const a of data.actions || []) {
          try {
            const note = await act(a);
            if (note) setMessages((m) => [...m, { role: "note", content: note }]);
          } catch (err) {
            setMessages((m) => [...m, { role: "note", content: err.message || t("flo.busy"), error: true }]);
          }
        }
      } catch (err) {
        setMessages((m) => [...m, { role: "note", content: err.message || t("flo.busy"), error: true }]);
      } finally {
        setBusy(false);
      }
    },
    [busy, messages, context, act, t],
  );

  const canListen = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
  const listen = () => {
    if (listening) {
      speech.current?.stop();
      return;
    }
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new Rec();
    rec.lang = SPEECH_LANG[lang] || "en-IN";
    rec.interimResults = true;
    rec.onresult = (e) => {
      const said = Array.from(e.results).map((r) => r[0].transcript).join(" ");
      setInput(said);
      if (e.results[e.results.length - 1].isFinal) send(said);
    };
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    speech.current = rec;
    setListening(true);
    rec.start();
  };

  // On the sign-in page Flo could only repeat the form, and on phones would sit on top of it.
  if (status === "loading" || router.pathname === "/login") return null;
  const signedIn = status === "signed_in";
  const first = (user?.name || "").split(" ")[0];

  const panel = (
    <motion.div
      role="dialog"
      aria-label={t("flo.title")}
      initial={{ opacity: 0, scale: 0.92, y: side.below ? -8 : 8 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.94, y: side.below ? -8 : 8 }}
      transition={{ type: "spring", stiffness: 380, damping: 30 }}
      style={{ transformOrigin: `${side.right ? "right" : "left"} ${side.below ? "top" : "bottom"}` }}
      className={`fixed inset-x-2 bottom-2 z-[57] flex max-h-[78vh] flex-col overflow-hidden rounded-2xl border border-subtle bg-card shadow-[0_24px_70px_-20px_rgba(9,9,11,0.35)] sm:inset-x-auto sm:w-[380px] ${
        side.right ? "sm:right-5" : "sm:left-5"
      } ${side.below ? "sm:bottom-auto sm:top-[76px]" : "sm:bottom-24"}`}
    >
      <div className="flex items-center gap-3 border-b border-subtle px-4 py-3">
        <FloFace size={34} thinking={busy} />
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-semibold leading-tight text-primary">Flo</p>
          <p className="truncate text-[12.5px] text-muted">{busy ? t("flo.thinking") : t("flo.sub")}</p>
        </div>
        <button type="button" onClick={() => setOpen(false)} aria-label={t("flo.close")} className="rounded-full p-1.5 text-muted hover:bg-hover hover:text-primary">
          <X size={17} />
        </button>
      </div>

      <div ref={list} aria-live="polite" className="flex-1 space-y-2.5 overflow-y-auto px-4 py-4">
        <Bubble role="assistant">{signedIn ? t("flo.hello", { name: first || "there" }) : t("flo.signedOut")}</Bubble>
        {messages.map((m, i) => (
          <Bubble key={i} role={m.role} error={m.error}>
            {m.content}
          </Bubble>
        ))}
        {busy && (
          <div className="flex items-center gap-1.5 pl-1" aria-label={t("flo.thinking")}>
            {[0, 1, 2].map((d) => (
              <motion.span key={d} className="h-1.5 w-1.5 rounded-full bg-muted" animate={{ opacity: [0.3, 1, 0.3] }} transition={{ duration: 1, repeat: Infinity, delay: d * 0.18 }} />
            ))}
          </div>
        )}
        {signedIn && messages.length === 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {CHIPS.map((c) => (
              <button key={c} type="button" onClick={() => (c === "flo.chip.check" ? (setInput(t("flo.chip.checkPrefill")), field.current?.focus()) : send(t(c)))} className="rounded-full border border-subtle bg-surface px-3 py-1.5 text-[12.5px] text-secondary transition-colors hover:border-active hover:text-primary">
                {t(c)}
              </button>
            ))}
          </div>
        )}
      </div>

      {signedIn ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
          className="flex items-end gap-2 border-t border-subtle p-3"
        >
          <label htmlFor="flo-input" className="sr-only">{t("flo.placeholder")}</label>
          <textarea
            id="flo-input"
            ref={field}
            rows={1}
            value={input}
            maxLength={2000}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            placeholder={listening ? t("flo.listening") : t("flo.placeholder")}
            className="max-h-28 min-h-[40px] flex-1 resize-none rounded-xl border border-subtle bg-surface px-3 py-2.5 text-[14px] text-primary outline-none placeholder:text-muted focus:border-active"
          />
          {canListen && (
            <button type="button" onClick={listen} aria-label={t("flo.mic")} aria-pressed={listening} className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full border transition-colors ${listening ? "border-red bg-red text-white" : "border-subtle text-secondary hover:text-primary"}`}>
              <Mic size={17} />
            </button>
          )}
          <button type="submit" disabled={busy || !input.trim()} aria-label={t("flo.send")} className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary text-white transition-opacity disabled:opacity-35">
            {busy ? <Loader2 size={17} className="animate-spin" /> : <ArrowUp size={18} />}
          </button>
        </form>
      ) : (
        <div className="border-t border-subtle p-3">
          <a href={signInUrl(router.asPath)} className="btn-red w-full">{t("flo.signIn")}</a>
        </div>
      )}
    </motion.div>
  );

  return (
    <>
      <div className="pointer-events-none fixed inset-0 z-[56]">
        <motion.button
          ref={launcher}
          type="button"
          drag
          dragMomentum={false}
          dragElastic={0}
          onDragStart={() => {
            dragged.current = true;
          }}
          onDragEnd={() => {
            const maxX = window.innerWidth - SIZE - 8;
            const maxY = window.innerHeight - SIZE - 8;
            x.set(Math.min(Math.max(x.get(), 8), maxX));
            y.set(Math.min(Math.max(y.get(), 64), maxY));
            try {
              window.localStorage.setItem(POS, JSON.stringify({ x: x.get(), y: y.get() }));
            } catch {
              /* private mode */
            }
            setTimeout(() => (dragged.current = false), 0);
          }}
          onClick={() => {
            if (dragged.current) return;
            open ? setOpen(false) : show();
          }}
          style={{ x, y, width: SIZE, height: SIZE }}
          whileHover={{ scale: 1.06 }}
          whileTap={{ scale: 0.94 }}
          aria-label={open ? t("flo.close") : t("flo.open")}
          aria-expanded={open}
          title={t("flo.open")}
          className="flo-bob pointer-events-auto absolute left-0 top-0 cursor-grab touch-none rounded-full drop-shadow-[0_10px_18px_rgba(225,29,46,0.35)] active:cursor-grabbing"
        >
          <FloFace look={look} thinking={busy} />
          {!open && messages.length === 0 && (
            <span className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-white bg-green" aria-hidden="true" />
          )}
        </motion.button>
      </div>
      <AnimatePresence>{open && panel}</AnimatePresence>
    </>
  );
}

function Bubble({ role, error, children }) {
  if (role === "note") {
    return <p className={`pl-1 text-[12px] font-medium ${error ? "text-red" : "text-green"}`}>{error ? "⚠ " : "✓ "}{children}</p>;
  }
  const mine = role === "user";
  return (
    <div className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <p className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-[14px] leading-relaxed ${mine ? "rounded-br-md bg-primary text-white" : "rounded-bl-md bg-surface text-primary"}`}>
        {children}
      </p>
    </div>
  );
}
