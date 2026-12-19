import { ArrowLeft, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { postAuth, waitForBackend } from "@/lib/auth";
import { tx } from "@/lib/i18n";

const input = "w-full rounded-xl border border-active bg-white px-3.5 py-2.5 text-[15px] text-primary outline-none transition-colors placeholder:text-muted focus:border-primary";
const textButton = "text-[13.5px] font-medium text-primary underline-offset-4 hover:underline disabled:opacity-50";

function Field({ id, label, ...props }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-[13.5px] font-medium text-primary">{label}</label>
      <input id={id} required className={input} {...props} />
    </div>
  );
}

/**
 * Sign in with an email address: a one-time code (when the server can send mail) or a password (when Firebase is on).
 * `onFirebase(idToken)` and `onSession()` finish the sign-in; `onError` / `onNotice` show one message above the form.
 */
export default function EmailSignIn({ codes, passwords, firebase, onFirebase, onSession, onError, onNotice }) {
  const [mode, setMode] = useState(codes ? "code" : "password"); // code | enter-code | password | create | verify
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [wait, setWait] = useState(0); // seconds until another code or link can be asked for

  useEffect(() => {
    if (!wait) return undefined;
    const id = setTimeout(() => setWait((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);

  const go = (next) => {
    onError(null);
    onNotice(null);
    setMode(next);
  };

  const run = async (work) => {
    if (busy) return;
    setBusy(true);
    onError(null);
    onNotice(null);
    try {
      await work();
    } catch (err) {
      if (firebase && err?.code) onError((await firebase()).firebaseMessage(err));
      else onError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const sendCode = () =>
    run(async () => {
      await waitForBackend();
      await postAuth("email-code", { email });
      setCode("");
      setMode("enter-code");
      setWait(60);
    });

  const submit = (e) => {
    e.preventDefault();
    if (mode === "code") return sendCode();
    return run(async () => {
      if (mode === "enter-code") {
        await postAuth("email-code/verify", { email, code });
        await onSession();
        return;
      }
      const f = await firebase();
      if (mode === "create") {
        await f.createAccount(email.trim(), password, name.trim());
        setMode("verify");
        setWait(60);
        return;
      }
      const token = mode === "verify" ? await f.verifiedIdToken() : await f.passwordIdToken(email.trim(), password);
      if (token) return void (await onFirebase(token));
      if (mode === "verify") onError(tx("That address is not verified yet. Open the link in the email, then press the button again."));
      setMode("verify");
    });
  };

  const button = {
    code: tx("Email me a code"),
    "enter-code": tx("Sign in"),
    password: tx("Sign in"),
    create: tx("Create account"),
    verify: tx("I opened the link"),
  }[mode];

  return (
    <form onSubmit={submit} className="space-y-3.5" noValidate={false}>
      {mode === "enter-code" && (
        <>
          <p className="text-[14px] leading-relaxed text-secondary">{tx("We sent a 6-digit code to")}{" "}<strong className="font-semibold text-primary">{email}</strong>{tx(". It works for 10 minutes.")}</p>
          <Field id="login-code" label={tx("Code")} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" title={tx("6 digits")} autoFocus />
        </>
      )}
      {mode === "verify" && (
        <p className="text-[14px] leading-relaxed text-secondary">{tx("We sent a link to")}{" "}<strong className="font-semibold text-primary">{email}</strong>{tx(". Open it to verify your address, then come back here. If it is not in your inbox, check spam.")}</p>
      )}
      {mode === "create" && <Field id="login-name" label={tx("Your name")} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={200} />}
      {["code", "password", "create"].includes(mode) && (
        <Field id="login-email" label={tx("Email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder={tx("you@example.com")} maxLength={320} />
      )}
      {["password", "create"].includes(mode) && (
        <Field
          id="login-password"
          label={mode === "create" ? tx("Password (at least 8 characters)") : "Password"}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete={mode === "create" ? "new-password" : "current-password"}
          minLength={mode === "create" ? 8 : undefined}
        />
      )}

      <button type="submit" disabled={busy} className="btn-red w-full !py-3 !text-[15px]">
        {busy && <Loader2 size={16} className="animate-spin" aria-hidden="true" />}
        {button}
      </button>

      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        {mode === "code" && passwords && <button type="button" className={textButton} onClick={() => go("password")}>{tx("Use a password instead")}</button>}
        {mode === "password" && (
          <>
            <button type="button" className={textButton} onClick={() => go("create")}>{tx("Create an account")}</button>
            <button
              type="button"
              className={textButton}
              disabled={busy}
              onClick={() =>
                run(async () => {
                  if (!email.trim()) throw new Error("Enter your email above first, then press this again.");
                  await (await firebase()).resetPassword(email.trim());
                  onNotice(tx("If that address has an account, a link to set a new password is on its way."));
                })
              }
            >
{tx("Forgot password?")}
</button>
            {codes && <button type="button" className={textButton} onClick={() => go("code")}>{tx("Email me a code instead")}</button>}
          </>
        )}
        {mode === "create" && <button type="button" className={textButton} onClick={() => go("password")}>{tx("I already have an account")}</button>}
        {(mode === "enter-code" || mode === "verify") && (
          <>
            <button type="button" className={`${textButton} inline-flex items-center gap-1`} onClick={() => go(mode === "verify" ? "password" : "code")}>
              <ArrowLeft size={14} aria-hidden="true" />{" "}{tx("Use another email")}</button>
            <button
              type="button"
              className={textButton}
              disabled={busy || wait > 0}
              onClick={() =>
                mode === "enter-code"
                  ? sendCode()
                  : run(async () => {
                      await (await firebase()).resendVerification();
                      setWait(60);
                      onNotice(tx("A new link is on its way."));
                    })
              }
            >
              {wait > 0 ? `Send again in ${wait}s` : tx("Send again")}
            </button>
          </>
        )}
      </div>
    </form>
  );
}
