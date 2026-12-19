import {
  Bot, CheckCircle2, Chrome, FileText, Inbox, LogOut, Mail, MessageCircle, Play, Power, RefreshCw, Shield, ShieldAlert, Trash2,
  Upload, UserRound, Languages,
} from "lucide-react";
import Head from "next/head";
import { useRouter } from "next/router";
import { useCallback, useEffect, useState } from "react";
import toast from "react-hot-toast";

import {
  connectGmail,
  createExtensionToken,
  deleteAccount,
  deleteMyFile,
  disconnectGmail,
  getAgentSettings,
  getAgentStatus,
  getGlobalPause,
  listMyFiles,
  resumeAgent,
  setGlobalPause,
  stopAgent,
  setAgentSettings,
  updateMyFile,
  uploadMyFile,
  getMailStatus,
  getPolicy,
  getWhatsAppLink,
  listExtensionTokens,
  newWhatsAppCode,
  revokeExtensionToken,
  setMailProvider,
  setPolicyMode,
  signOutEverywhere,
  syncMail,
  unlinkWhatsApp,
} from "@/lib/api";
import LookAndSound from "@/components/LookAndSound";
import { leaveFirebase, signOut, useAuth } from "@/lib/auth";
import { FIREBASE_ENABLED } from "@/lib/config";
import { useT, tx, uiLang, txWord } from "@/lib/i18n";
import { useConfig } from "@/lib/useConfig";
import { timeAgo } from "@/lib/theme";

const GMAIL_ERRORS_CACHE = {};
// Built once per interface language, so its text follows the language switch.
const GMAIL_ERRORS = () => (GMAIL_ERRORS_CACHE[uiLang()] ||= ({
  denied: tx("You cancelled the Google consent screen."),
  missing_code: tx("Google did not send a code back. Try again."),
  scope_not_allowed: tx("Google granted more access than FactFlow accepts, so it was refused and revoked."),
  address_taken: tx("That Gmail address is already connected to another FactFlow account."),
  not_configured: tx("Gmail is not set up on the server yet."),
  google_unreachable: tx("Google could not be reached. Try again in a moment."),
  auth_failed: tx("The connection request expired or was already used. Start again."),
}));
function Section({ icon: Icon, title, children, aside }) {
  return (
    <section className="rounded-lg border border-subtle bg-card p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="m-0 flex items-center gap-2 font-display text-[18px] font-semibold text-primary">
          <Icon size={18} className="text-red" /> {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Status({ ok, children }) {
  return (
    <span
      className="mono inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px]"
      style={{ borderColor: ok ? "rgba(22,163,74,0.45)" : "#d4d4d8", color: ok ? "#16a34a" : "#71717a" }}
    >
      {ok && <CheckCircle2 size={11} />} {children}
    </span>
  );
}

export default function SettingsPage() {
  const router = useRouter();
  const { user } = useAuth();
  const config = useConfig();
  const t = useT();
  const whatsappOn = Boolean(config?.whatsapp?.enabled);
  const [mail, setMail] = useState(null);
  const [policy, setPolicy] = useState(null);
  const [tokens, setTokens] = useState([]);
  const [whatsapp, setWhatsapp] = useState(null);
  const [code, setCode] = useState(null);
  const [extensionPresent, setExtensionPresent] = useState(false);
  const [busy, setBusy] = useState(null);
  const [agent, setAgent] = useState(null);
  const [agentStatus, setAgentStatus] = useState(null);
  const [globalPause, setGlobalPauseState] = useState(null);
  const [myFiles, setMyFiles] = useState([]);
  const isAdmin = user?.role === "admin";

  const load = useCallback(async () => {
    const results = await Promise.allSettled([getMailStatus(), getPolicy(), listExtensionTokens(), getWhatsAppLink(),
      getAgentSettings(), listMyFiles(), getAgentStatus(), isAdmin ? getGlobalPause() : Promise.resolve(null)]);
    const [m, p, t, w, a, f, s, g] = results.map((r) => (r.status === "fulfilled" ? r.value : null));
    setAgentStatus(s);
    setGlobalPauseState(g);
    setMail(m);
    setPolicy(p);
    setTokens(t?.items || []);
    setWhatsapp(w);
    setAgent(a);
    setMyFiles(f?.items || []);
    const failed = results.find((r) => r.status === "rejected");
    if (failed) toast.error(failed.reason?.message || tx("Some settings could not be loaded."));
  }, [isAdmin]);

  useEffect(() => {
    load();
    setExtensionPresent(document.documentElement.dataset.factflowExtension === "1");
    const onConnected = (e) => {
      if (e.source === window && e.data?.type === "FACTFLOW_EXTENSION_CONNECTED") toast.success(tx("Browser extension connected."));
    };
    window.addEventListener("message", onConnected);
    return () => window.removeEventListener("message", onConnected);
  }, [load]);

  // Coming back from Google's Gmail consent screen
  useEffect(() => {
    const { gmail, reason } = router.query;
    if (!gmail) return;
    if (gmail === "connected") toast.success(tx("Gmail connected. Your agent will check new mail automatically."));
    else toast.error(GMAIL_ERRORS()[reason] || tx("Gmail could not be connected."));
    router.replace("/settings", undefined, { shallow: true });
  }, [router]);

  const run = async (key, fn, success) => {
    setBusy(key);
    try {
      const out = await fn();
      if (success) toast.success(success);
      await load();
      return out;
    } catch (err) {
      toast.error(err.message);
      return null;
    } finally {
      setBusy(null);
    }
  };

  // access "read": FactFlow only reads and checks; "act": it may also label, archive and send (asked separately)
  const startGmail = async (access = "read") => {
    setBusy("gmail");
    try {
      const { auth_url: url } = await connectGmail(access);
      window.location.assign(url);
    } catch (err) {
      toast.error(err.message);
      setBusy(null);
    }
  };

  const changeMode = (mode) => {
    if (mode === policy?.mode) return;
    if (mode === "balanced" && !window.confirm(tx("Balanced mode lets your agent do more on its own. Switch to balanced?"))) return;
    run("policy", () => setPolicyMode(mode, mode === "balanced"), `Policy set to ${mode}.`);
  };

  const connectExtension = () =>
    run("extension", async () => {
      const made = await createExtensionToken(tx("Browser extension"));
      // Handed straight to the FactFlow extension's content script on this page; never shown or copied.
      window.postMessage({ type: "FACTFLOW_CONNECT_EXTENSION", token: made.token, site: window.location.origin }, window.location.origin);
      return made;
    });

  const onUpload = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      toast.error(tx("Files can be at most 10 MB."));
      return;
    }
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
    await run("upload", () => uploadMyFile({ filename: file.name, content_type: file.type || "application/octet-stream",
      data_base64: data, shareable: false }), `${file.name} added. Mark it tx("OK to send") if your agent may send it.`);
  };

  const removeAccount = async () => {
    if (!window.confirm(tx("Delete your FactFlow account? Gmail access is revoked and all your checks, mail history, files and settings are deleted. This cannot be undone."))) return;
    try {
      await deleteAccount();
      if (FIREBASE_ENABLED) {
        const removed = await import("@/lib/firebase").then((f) => f.deleteFirebaseAccount()).then(() => true, () => false);
        if (!removed) window.alert(tx("Your FactFlow data is deleted. Your sign-in record could not be removed, because Firebase asks for a recent sign-in first. Sign in and delete again to remove it too."));
        await leaveFirebase();
      }
      window.location.assign("/login?signed_out=1");
    } catch (err) {
      toast.error(err.message);
    }
  };

  const gmail = mail?.gmail;
  const gmailConnected = gmail?.status === "connected";

  return (
    <>
      <Head>
        <title>Agent settings — FactFlow</title>
      </Head>
      <div className="mx-auto max-w-3xl px-4 py-10">
        <div className="mb-8">
          <div className="mono mb-2 text-[11px] text-red">{tx("Your agent")}</div>
          <h1 className="m-0 font-display text-[32px] font-bold tracking-tight text-primary">{tx("Settings")}</h1>
          <p className="mt-2 text-[15px] text-secondary">{tx("Everything here belongs to your account only. Nobody else can see your checks, your mail or your settings.")}</p>
        </div>

        <div className="space-y-5">
          <Section icon={Languages} title={t("settings.lookAndSound")}>
            <LookAndSound />
          </Section>

          <Section icon={UserRound} title={tx("Account")}>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                {user?.picture_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={user.picture_url} alt="" referrerPolicy="no-referrer" className="h-11 w-11 rounded-full" />
                )}
                <div>
                  <div className="text-[15px] font-semibold text-primary">{user?.name || user?.email}</div>
                  <div className="text-[13px] text-secondary">
                    {user?.email} {user?.role === "admin" && <Status ok>ADMIN</Status>}
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={signOut} className="btn-ghost !py-2 !text-[13px]">
                  <LogOut size={14} />{" "}{tx("Sign out")}</button>
                <button
                  type="button"
                  onClick={async () => {
                    if (!window.confirm(tx("Sign out on every device and browser?"))) return;
                    await run("everywhere", signOutEverywhere);
                    await signOut(); // also leaves Firebase in this browser
                  }}
                  className="btn-ghost !py-2 !text-[13px]"
                >
{tx("Sign out everywhere")}
</button>
              </div>
            </div>
          </Section>

          <Section
            icon={Mail}
            title={tx("Gmail")}
            aside={gmail ? <Status ok={gmailConnected}>{gmailConnected ? txWord("connected") : txWord(gmail.status)}</Status> : null}
          >
            {gmailConnected ? (
              <>
                <p className="m-0 text-[14px] text-secondary">{tx("Your agent reads")}{" "}<span className="text-primary">{gmail.email_address}</span> and checks each new email
                  {mail?.poll_enabled ? ` about every ${Math.round(mail.poll_seconds)} seconds` : ""}.
                  {gmail.last_sync_at ? ` Last checked ${timeAgo(gmail.last_sync_at)}.` : ""}
                </p>
                {gmail.last_error && <p className="mt-2 text-[13px] text-orange">Last problem: {gmail.last_error}</p>}
                {gmail.access === "read" ? (
                  <div className="mt-3 rounded-md border border-subtle bg-surface p-3 text-[13px] text-secondary">
                    <span className="font-semibold text-primary">{tx("Read-only (least access).")}</span> FactFlow checks every email
                    and warns you here, but changes nothing in Gmail: no labels, no quarantine, no replies. To let it act,
                    allow it once; it still asks you before anything risky.
                    <button type="button" disabled={busy === "gmail"} onClick={() => startGmail("act")} className="btn-red mt-2 !py-1.5 !px-3 !text-[12px]">{tx("Let FactFlow act on my mail")}</button>
                  </div>
                ) : (
                  <p className="mt-3 text-[12.5px] text-muted">{tx("FactFlow can read, label, archive and send from this Gmail. It never deletes mail. To go back to read-only, disconnect and connect again.")}</p>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  <button type="button" disabled={busy === "sync"} onClick={() => run("sync", syncMail, tx("Checked for new mail."))} className="btn-ghost !py-2 !text-[13px]">
                    <RefreshCw size={14} className={busy === "sync" ? "animate-spin" : ""} />{" "}{tx("Check now")}</button>
                  <button
                    type="button"
                    disabled={busy === "gmail-off"}
                    onClick={() => window.confirm(tx("Disconnect Gmail? FactFlow revokes its access at Google and deletes the stored token.")) && run("gmail-off", disconnectGmail, tx("Gmail disconnected."))}
                    className="btn-ghost !py-2 !text-[13px]"
                  >
{tx("Disconnect")}
</button>
                </div>
              </>
            ) : (
              <>
                <p className="m-0 text-[14px] text-secondary">
                  {gmail?.reconnect_required
                    ? tx("Google ended FactFlow's access (in testing mode this happens about once a week). Reconnect to keep your agent working.")
                    : tx("Connect your Gmail and your agent checks every new email for hidden instructions, scams, spoofed senders and false claims. Anything risky waits for you.")}
                </p>
                <button type="button" disabled={busy === "gmail" || gmail?.configured === false} onClick={() => startGmail("read")} className="btn-red mt-4 !py-2 !px-5 !text-[13px]">
                  <Mail size={14} /> {gmail?.reconnect_required ? tx("Reconnect Gmail") : tx("Connect Gmail")}
                </button>
                {gmail?.configured === false && <p className="mt-2 text-[12.5px] text-muted">{tx("Gmail is not set up on this server yet.")}</p>}
                {gmail?.configured !== false && (
                  <p className="mt-2 text-[12.5px] text-muted">{tx("FactFlow asks Google only to read at first. Labelling and sending are a separate choice later.")}</p>
                )}
              </>
            )}
            {mail && (
              <div className="mt-5 border-t border-subtle pt-4">
                <div className="mb-2 flex items-center gap-2 text-[13px] text-secondary">
                  <Inbox size={14} />{" "}{tx("Which inbox your agent reads")}</div>
                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={tx("Inbox")}>
                  {[
                    ["auto", tx("Gmail when connected")],
                    ["gmail", tx("Gmail only")],
                    ["eml", tx("Demo inbox")],
                  ].map(([value, label]) => (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={mail.provider_setting === value}
                      onClick={() => mail.provider_setting !== value && run("provider", () => setMailProvider(value))}
                      className="rounded-full border px-3.5 py-1.5 text-[12.5px] transition-colors"
                      style={mail.provider_setting === value ? { borderColor: "#e11d2e", background: "rgba(225,29,46,0.1)", color: "#18181b" } : { borderColor: "#d4d4d8", color: "#71717a" }}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </Section>

          <Section icon={Bot} title={tx("What your agent does on its own")} aside={agent ? <Status ok>{txWord(agent.autonomy)}</Status> : null}>
            {agent && (
              <>
                {agentStatus?.paused && (
                  <div className="mb-4 flex flex-col gap-3 rounded-md border p-4 sm:flex-row sm:items-center sm:justify-between"
                    style={{ borderColor: "rgba(225,29,46,0.45)", background: "rgba(225,29,46,0.06)" }} role="status">
                    <div className="flex items-start gap-3 text-[13.5px] text-secondary">
                      <ShieldAlert size={18} className="mt-0.5 shrink-0 text-red" />
                      <span>
                        <span className="font-semibold text-primary">{tx("Your agent is paused")}</span>
                        {agentStatus.scope === "global" ? " for everyone by an admin" : ""}: {agentStatus.reason}. It still
                        checks and quarantines mail, but sends nothing on its own; queued messages are held.
                      </span>
                    </div>
                    {agentStatus.scope === "user" && (
                      <button type="button" disabled={busy === "resume"} onClick={() => run("resume", resumeAgent, tx("Your agent is running again."))}
                        className="btn-ghost shrink-0 !py-2 !text-[13px]">
                        <Play size={14} />{" "}{tx("Resume")}</button>
                    )}
                  </div>
                )}
                <div className="grid gap-3 sm:grid-cols-3">
                  {[
                    ["auto", tx("Automatic"), tx("Answers routine mail from people you write to and sends files you marked OK, with a couple of minutes to undo. Everything else asks you.")],
                    ["drafts", tx("Drafts only"), tx("Writes the replies but never sends one until you approve it.")],
                    ["off", "Off", tx("Only reads, checks, labels and quarantines. Never writes back.")],
                  ].map(([value, label, text]) => (
                    <button key={value} type="button" disabled={busy === "agent"} aria-pressed={agent.autonomy === value}
                      onClick={() => agent.autonomy !== value && run("agent", () => setAgentSettings({ autonomy: value }), `Your agent is now: ${label}.`)}
                      className="rounded-md border p-4 text-left transition-colors"
                      style={agent.autonomy === value ? { borderColor: "#e11d2e", background: "rgba(225,29,46,0.08)" } : { borderColor: "#d4d4d8" }}>
                      <div className="font-display text-[15px] font-semibold text-primary">{label}</div>
                      <div className="mt-1 text-[12.5px] leading-relaxed text-secondary">{text}</div>
                    </button>
                  ))}
                </div>
                <label className="mt-4 flex items-center gap-3 text-[13.5px] text-secondary">
                  <input type="checkbox" checked={agent.digest_enabled} disabled={busy === "agent"}
                    onChange={(e) => run("agent", () => setAgentSettings({ digest_enabled: e.target.checked }))} className="h-4 w-4 accent-[#e11d2e]" />{tx("Email me a daily digest of what my agent did")}</label>
                <p className="mt-3 text-[12.5px] text-muted">{tx("Money, passwords, ID numbers, unknown senders, hidden instructions and anything unusual always wait for you, whatever you choose here. If your agent ever behaves unusually (a burst of sends, many files or new addresses), it pauses itself and tells you.")}</p>
                <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-subtle pt-4">
                  <button type="button" disabled={busy === "stop"}
                    onClick={() => window.confirm(tx("Stop everything? Every message waiting to be sent is cancelled, your agent is turned off and paused."))
                      && run("stop", stopAgent, tx("Stopped. Nothing will be sent."))}
                    className="btn-red !py-2 !px-4 !text-[13px]">
                    <Power size={14} />{" "}{tx("Stop everything")}</button>
                  <span className="text-[12.5px] text-muted">{tx("Cancels every queued message and pauses your agent at once.")}</span>
                </div>
              </>
            )}
          </Section>

          {isAdmin && (
            <Section icon={ShieldAlert} title={tx("Every agent (admin)")} aside={globalPause ? <Status ok={!globalPause.paused}>{globalPause.paused ? "PAUSED" : "RUNNING"}</Status> : null}>
              <p className="m-0 text-[14px] text-secondary">
                The kill switch pauses every user&apos;s agent at once: they keep checking and quarantining mail but send
                nothing on their own until you resume.
                {globalPause?.paused && <> Paused: {globalPause.reason}.</>}
              </p>
              <button type="button" disabled={busy === "global"}
                onClick={() => {
                  if (globalPause?.paused) return run("global", () => setGlobalPause(false), tx("Every agent is running again."));
                  const reason = window.prompt(tx("Pause every agent. Reason (shown to users):"), tx("Security incident"));
                  return reason !== null && run("global", () => setGlobalPause(true, reason), tx("Every agent is paused."));
                }}
                className="btn-red mt-4 !py-2 !px-4 !text-[13px]">
                {globalPause?.paused ? <><Play size={14} />{" "}{tx("Resume every agent")}</> : <><Power size={14} />{" "}{tx("Pause every agent")}</>}
              </button>
            </Section>
          )}

          <Section icon={FileText} title={tx("My files")} aside={<Status ok={myFiles.some((f) => f.shareable)}>{myFiles.length} FILE{myFiles.length === 1 ? "" : "S"}</Status>}>
            <p className="m-0 text-[14px] text-secondary">{tx("When a teammate asks for one of these by email, your agent can send it, but only if you marked it OK to send, the sender is verified and exactly one file matches. Otherwise it asks you. Up to 10 MB each.")}</p>
            <label className="btn-ghost mt-4 inline-flex cursor-pointer !py-2 !text-[13px]">
              <Upload size={14} /> {busy === "upload" ? "Uploading…" : tx("Add a file")}
              <input type="file" className="sr-only" onChange={onUpload} disabled={busy === "upload"} />
            </label>
            {myFiles.length > 0 && (
              <ul className="mt-4 divide-y divide-subtle rounded-md border border-subtle">
                {myFiles.map((f) => (
                  <li key={f.id} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5 text-[13px]">
                    <span className="min-w-0 truncate text-primary">{f.filename} <span className="text-muted">· {Math.max(1, Math.round(f.size / 1024))} KB</span></span>
                    <span className="flex items-center gap-3">
                      <label className="flex items-center gap-2 text-secondary">
                        <input type="checkbox" checked={f.shareable} onChange={(e) => run(`f-${f.id}`, () => updateMyFile(f.id, { shareable: e.target.checked }))}
                          className="h-4 w-4 accent-[#e11d2e]" />{tx("OK to send")}</label>
                      <button type="button" onClick={() => window.confirm(`Delete ${f.filename}?`) && run(`fd-${f.id}`, () => deleteMyFile(f.id), tx("File deleted."))}
                        className="rounded p-1.5 text-secondary hover:bg-hover hover:text-primary" aria-label={`Delete ${f.filename}`}>
                        <Trash2 size={14} />
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section icon={Shield} title={tx("Safety rules")} aside={policy ? <Status ok>{txWord(policy.mode)}</Status> : null}>
            {policy && (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  {[
                    ["strict", tx("Strict"), tx("Anything with a warning sign waits for you. Only reading, notes and protective steps run on their own.")],
                    ["balanced", tx("Balanced"), tx("Routine steps on safe mail run on their own. Money, new recipients and suspicious mail still wait for you.")],
                  ].map(([value, label, text]) => (
                    <button
                      key={value}
                      type="button"
                      disabled={busy === "policy"}
                      onClick={() => changeMode(value)}
                      className="rounded-md border p-4 text-left transition-colors"
                      style={policy.mode === value ? { borderColor: "#e11d2e", background: "rgba(225,29,46,0.08)" } : { borderColor: "#d4d4d8" }}
                      aria-pressed={policy.mode === value}
                    >
                      <div className="font-display text-[15px] font-semibold text-primary">{label}</div>
                      <div className="mt-1 text-[13px] leading-relaxed text-secondary">{text}</div>
                    </button>
                  ))}
                </div>
                <p className="mt-3 text-[12.5px] text-muted">
                  {tx("In both modes, instructions hidden inside an email are never carried out, and data never leaves for unknown sites.")}
                  {policy.allowed_domains?.length ? ` Trusted recipient domains: ${policy.allowed_domains.join(", ")}.` : ""}
                </p>
              </>
            )}
          </Section>

          <Section icon={Chrome} title={tx("Browser extension")} aside={<Status ok={tokens.length > 0}>{tokens.length ? "CONNECTED" : "NOT CONNECTED"}</Status>}>
            <p className="m-0 text-[14px] text-secondary">{tx("Select text on any page, including WhatsApp Web, right-click")}{" "}<span className="text-primary">{tx("Verify with FactFlow")}</span>{tx(", and the check lands in your account.")}</p>
            {extensionPresent ? (
              <button type="button" disabled={busy === "extension"} onClick={connectExtension} className="btn-red mt-4 !py-2 !px-5 !text-[13px]">
                <Chrome size={14} /> {tokens.length ? tx("Connect again") : tx("Connect this browser's extension")}
              </button>
            ) : (
              <p className="mt-3 rounded-md border border-subtle bg-surface p-3 text-[13px] text-secondary">{tx("The FactFlow extension is not installed in this browser. Load the")}{" "}<span className="mono">{tx("extension")}</span> folder from the
                FactFlow repository (chrome://extensions → Developer mode → Load unpacked), then reload this page.
              </p>
            )}
            {tokens.length > 0 && (
              <ul className="mt-4 divide-y divide-subtle rounded-md border border-subtle">
                {tokens.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2.5 text-[13px]">
                    <span className="text-secondary">
                      <span className="mono text-primary">{t.prefix}…</span> · connected {timeAgo(t.created_at)}
                      {t.last_used_at ? ` · last used ${timeAgo(t.last_used_at)}` : ""}
                    </span>
                    <button type="button" onClick={() => run(`rev-${t.id}`, () => revokeExtensionToken(t.id), tx("Extension disconnected."))} className="rounded p-1.5 text-secondary hover:bg-hover hover:text-primary" aria-label={tx("Disconnect this extension")}>
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section icon={MessageCircle} title={tx("WhatsApp")} aside={whatsappOn && whatsapp ? <Status ok={whatsapp.linked_numbers > 0}>{whatsapp.linked_numbers ? "LINKED" : "NOT LINKED"}</Status> : <Status>{tx("Coming soon")}</Status>}>
            {!whatsappOn ? (
              <p className="m-0 text-[14px] text-secondary">{tx("Forwarding WhatsApp messages to FactFlow for a check is not switched on on this server yet. Until then, use the browser extension on WhatsApp Web, or paste the message on the Check page.")}</p>
            ) : (
              <>
<p className="m-0 text-[14px] text-secondary">
              Forward any message, screenshot or voice note to the FactFlow WhatsApp number{config?.whatsapp?.number ? ` (${config.whatsapp.number})` : ""} and the verdict comes back in the chat.
              {config?.whatsapp?.open_to_all ? " Linking your number is optional: it keeps those checks in your history." : " Link your number once so the checks are yours."}
            </p>
            {config?.whatsapp?.join_code && config?.whatsapp?.number ? (
              <div className="mt-4 rounded-md border border-subtle bg-surface p-4">
                <div className="text-[13px] text-secondary">First time? Send this message to {config.whatsapp.number} to join FactFlow&apos;s WhatsApp test line:</div>
                <div className="mono mt-2 text-[18px] font-semibold text-primary">{config.whatsapp.join_code}</div>
                <a
                  href={`https://wa.me/${config.whatsapp.number.replace(/\D/g, "")}?text=${encodeURIComponent(config.whatsapp.join_code)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-ghost mt-3 inline-flex !py-2 !text-[13px]"
                >
                  <MessageCircle size={14} />{" "}{tx("Open WhatsApp")}</a>
              </div>
            ) : null}
            {code ? (
              <div className="mt-4 rounded-md border border-subtle bg-surface p-4">
                <div className="text-[13px] text-secondary">{tx("Send this message from your WhatsApp to the FactFlow number within 10 minutes:")}</div>
                <div className="mono mt-2 text-[24px] font-semibold text-primary">{code.message}</div>
              </div>
            ) : null}
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy === "wa"}
                onClick={async () => setCode(await run("wa", newWhatsAppCode))}
                className="btn-red !py-2 !px-5 !text-[13px]"
              >
                <MessageCircle size={14} /> {code ? tx("New code") : tx("Link WhatsApp")}
              </button>
              {whatsapp?.linked_numbers > 0 && (
                <button type="button" onClick={() => window.confirm(tx("Unlink your WhatsApp number?")) && run("wa-off", unlinkWhatsApp, tx("WhatsApp unlinked."))} className="btn-ghost !py-2 !text-[13px]">{tx("Unlink")}</button>
              )}
            </div>
              </>
            )}
          </Section>

          <section className="rounded-lg border p-5 sm:p-6" style={{ borderColor: "rgba(225,29,46,0.35)" }}>
            <h2 className="m-0 font-display text-[16px] font-semibold text-primary">{tx("Delete my account and data")}</h2>
            <p className="mt-2 text-[13.5px] text-secondary">
              Revokes FactFlow&apos;s access to your Gmail and deletes your checks, mail history, files, contacts and settings.
            </p>
            <button type="button" onClick={removeAccount} className="btn-ghost mt-3 !py-2 !text-[13px]" style={{ borderColor: "rgba(225,29,46,0.5)", color: "#FF6B6B" }}>
              <Trash2 size={14} />{" "}{tx("Delete my account")}</button>
          </section>
        </div>
      </div>
    </>
  );
}
