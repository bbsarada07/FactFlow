import { Bot, Lock, ScanEye, Search } from "lucide-react";
import Head from "next/head";
import Link from "next/link";
import { useRouter } from "next/router";
import { useCallback, useEffect, useState } from "react";

import EmailSignIn from "@/components/EmailSignIn";
import Logo from "@/components/Logo";
import { leaveFirebase, postAuth, signInUrl, useAuth, useSignIn, waitForBackend } from "@/lib/auth";
import { FIREBASE_ENABLED } from "@/lib/config";
import { useLang, tx } from "@/lib/i18n";

const loadFirebase = () => import("@/lib/firebase");

/** Only pages of this site, and never the login page itself. */
function safeNext(path) {
  if (typeof path !== "string" || !/^\/(?![/\\])/.test(path) || path.startsWith("/login")) return "/";
  return path;
}

// Plain-language reasons for the error codes the backend puts in /login?error=...
const ERRORS = {
  cancelled: tx("Sign-in was cancelled. Try again whenever you are ready."),
  expired: tx("That sign-in took too long or started in another tab. Please try again."),
  missing_code: tx("Google did not send a sign-in code back. Please try again."),
  email_not_verified: tx("Google has not verified this email address, so it cannot be used."),
  not_allowed: tx("FactFlow is in private testing and this Google account is not on the invite list yet."),
  account_conflict: tx("This email is already linked to a different Google account."),
  not_configured: tx("Google sign-in is not set up on this server yet."),
  google_unreachable: tx("Google could not be reached. Please try again in a moment."),
  exchange_failed: tx("Google did not accept the sign-in. Please try again."),
  bad_token: tx("Google's answer could not be verified. Please try again."),
};

const POINTS = [
  { icon: Search, title: tx("Check a forward"), text: tx("A cited verdict in about 30 seconds, with a reply ready in English, Hindi and Telugu.") },
  { icon: ScanEye, title: tx("See what an AI reads"), text: tx("Hidden orders in emails (white or tiny text) are shown and blocked before any AI obeys.") },
  { icon: Bot, title: tx("An agent that asks first"), text: tx("It handles routine Gmail. Money, passwords and strangers always wait for you.") },
];

export default function LoginPage() {
  const router = useRouter();
  const { status, user, emailCode, refresh } = useAuth();
  const { lang, setLang, t } = useLang();
  const next = safeNext(router.query.next);
  const adding = router.query.add === "1"; // another account, without signing the current one out
  const signIn = useSignIn(next);
  const [message, setMessage] = useState(null); // from this page; replaces the one in the address
  const [notice, setNotice] = useState(null);
  const [google, setGoogle] = useState("idle"); // idle | checking | waking
  const phase = FIREBASE_ENABLED ? google : signIn.phase;
  const error = message || (typeof router.query.error === "string" && message !== "" ? ERRORS[router.query.error] || tx("Sign-in did not complete. Please try again.") : null);
  const showError = useCallback((text) => setMessage(text || ""), []);

  // Load Firebase ahead of the click: browsers only allow the Google window right after it.
  useEffect(() => {
    if (FIREBASE_ENABLED) loadFirebase().catch(() => {});
  }, []);

  const finishFirebase = async (idToken, onWaiting) => {
    await waitForBackend(onWaiting);
    await postAuth("firebase", { id_token: idToken });
    if (adding) return window.location.assign(next);
    await refresh();
    // The interface language follows the person; nothing here may hold up or undo the sign-in.
    loadFirebase()
      .then(async (f) => {
        const profile = await f.loadProfile();
        if (profile?.language && !window.localStorage.getItem("ff_ui_lang")) setLang(profile.language);
        else await f.saveProfile({ language: lang });
      })
      .catch(() => {});
  };

  const finishCode = async () => {
    await leaveFirebase();
    if (adding) return window.location.assign(next);
    await refresh();
  };

  const googleSignIn = async (event) => {
    if (!FIREBASE_ENABLED) return signIn.go(event);
    event.preventDefault();
    if (google !== "idle") return undefined;
    setGoogle("checking");
    showError(null);
    const f = await loadFirebase().catch(() => null);
    try {
      if (!f) throw new Error("Can't reach the sign-in service. Check your connection and try again.");
      await finishFirebase(await f.googleIdToken(), () => setGoogle("waking"));
    } catch (err) {
      showError(f ? f.firebaseMessage(err) : err.message);
    } finally {
      setGoogle("idle");
    }
    return undefined;
  };

  useEffect(() => {
    if (status === "signed_in" && !adding) router.replace(next);
  }, [status, next, router, adding]);

  return (
    <>
      <Head>
        <title>Sign in — FactFlow</title>
      </Head>
      <section className="relative flex min-h-[calc(100vh-var(--nav-height))] items-center justify-center overflow-hidden px-4 py-14">
        <div aria-hidden="true" className="ff-dots pointer-events-none absolute inset-0" style={{ maskImage: "radial-gradient(ellipse 70% 60% at 50% 40%, #000 15%, transparent 75%)", WebkitMaskImage: "radial-gradient(ellipse 70% 60% at 50% 40%, #000 15%, transparent 75%)" }} />
        <div className="relative grid w-full max-w-5xl items-center gap-10 lg:grid-cols-[1.1fr_1fr] lg:gap-16">
          <div>
            <Logo size={40} />
            <h1 className="mt-6 text-[36px] font-semibold leading-[1.05] text-primary sm:text-[48px]">{tx("The AI that knows")}{" "}<span className="text-red">{tx("who its boss is.")}</span>
            </h1>
            <p className="mt-4 max-w-[46ch] text-[16px] leading-relaxed text-secondary">{tx("Your own agent that fact-checks what you are told, runs your Gmail safely, and refuses orders hidden in the content it reads.")}</p>
            <ul className="mt-8 hidden space-y-4 lg:block">
              {POINTS.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex items-start gap-3.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-subtle bg-card text-primary">
                    <Icon size={17} aria-hidden="true" />
                  </span>
                  <span>
                    <span className="block text-[15px] font-semibold text-primary">{title}</span>
                    <span className="block text-[14px] leading-relaxed text-secondary">{text}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="ff-beam rounded-xl border border-subtle bg-card p-6 shadow-[0_24px_60px_-28px_rgba(9,9,11,0.3)] sm:p-8">
            <h2 className="text-[22px] font-semibold text-primary">{adding ? t("acct.addTitle") : tx("Sign in to FactFlow")}</h2>
            {adding && user && <p className="mt-1 text-[13.5px] text-secondary">{t("acct.staySignedIn", { email: user.email })}</p>}
            <p className="mb-6 mt-1 text-[14px] text-secondary">{tx("Free, and nothing to install. New here? Any of these creates your account.")}</p>
            {(notice || router.query.verified) && !error && (
              <p role="status" className="mb-4 rounded-lg border border-subtle bg-surface p-3 text-[13px] text-primary">
                {notice || tx("Your email is verified. Sign in to continue.")}
              </p>
            )}
            {router.query.signed_out && !error && !notice && (
              <p className="mb-4 rounded-md border border-subtle bg-surface p-3 text-[13px] text-secondary">{tx("You are signed out.")}</p>
            )}
            {error && (
              <p role="alert" className="mb-4 rounded-lg border p-3 text-[13px] text-primary" style={{ borderColor: "rgba(225,29,46,0.35)", background: "rgba(225,29,46,0.06)" }}>
                {error}
              </p>
            )}
            <a
              href={signInUrl(next)}
              onClick={googleSignIn}
              aria-busy={phase !== "idle"}
              className="flex w-full items-center justify-center gap-3 rounded-full border border-active bg-white px-4 py-3 text-[15px] font-semibold text-[#1f1f1f] shadow-sm transition-colors hover:bg-hover"
              style={phase !== "idle" ? { opacity: 0.7, cursor: "progress" } : undefined}
            >
              <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
                <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
                <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
                <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
                <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
              </svg>
              {phase === "waking" ? tx("Waking up FactFlow…") : phase === "checking" ? "Connecting…" : tx("Continue with Google")}
            </a>
            {phase === "waking" && (
              <p className="mt-3 text-center text-[12.5px] text-muted">{tx("The server sleeps when nobody has used it for a while. It is ready in under a minute.")}</p>
            )}
            {status === "signed_out" && (FIREBASE_ENABLED || emailCode) && (
              <>
                <div className="my-5 flex items-center gap-3 text-[12.5px] text-muted">
                  <span className="h-px flex-1 bg-[var(--border-subtle)]" />{" "}{tx("or use your email")}{" "}<span className="h-px flex-1 bg-[var(--border-subtle)]" />
                </div>
                <EmailSignIn codes={emailCode} passwords={FIREBASE_ENABLED} firebase={FIREBASE_ENABLED ? loadFirebase : null} onFirebase={finishFirebase} onSession={finishCode} onError={showError} onNotice={setNotice} />
              </>
            )}
            <p className="mt-6 flex items-start gap-2 text-[12.5px] leading-relaxed text-muted">
              <Lock size={13} className="mt-0.5 shrink-0" />
              FactFlow only needs your name and email. Gmail access is a separate, optional step in Settings, and you can
              disconnect it any time. Passwords are handled by Google Firebase; FactFlow never sees or stores them.
            </p>
            <p className="mt-4 text-[13.5px] text-secondary">
              <Link href="/about" className="font-medium text-primary hover:underline">{tx("How FactFlow works →")}</Link>
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
