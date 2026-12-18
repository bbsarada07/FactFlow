import { useState, useEffect, useCallback } from "react";
import Head from "next/head";
import Link from "next/link";
import {
  CheckSquare,
  ShieldAlert,
  AlertTriangle,
  RotateCw,
  Check,
  X,
  Clock,
  ArrowRight,
  User,
  Shield,
  HelpCircle,
  Lock,
  ServerOff,
  Paperclip,
  Send,
} from "lucide-react";
import toast from "react-hot-toast";

import AlertsList from "@/components/agent/AlertsList";
import OutgoingQueue from "@/components/agent/OutgoingQueue";
import ShieldNav from "@/components/shield/ShieldNav";
import SignInAgain from "@/components/SignInAgain";
import ShieldBadge from "@/components/shield/ShieldBadge";
import {
  listApprovals,
  decideApproval,
  escapeSuspiciousCharacters,
  ShieldApiError,
} from "@/lib/shieldApi";

const STATUS_FILTERS = ["all", "pending", "approved", "denied", "expired"];

export default function ShieldApprovalsPage() {
  const [approvals, setApprovals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("pending");
  const [decidingId, setDecidingId] = useState(null);
  const [drafts, setDrafts] = useState({}); // approval id -> reply text as edited by the user

  const fetchApprovals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const statusParam = filter === "all" ? null : filter;
      const res = await listApprovals(statusParam, 100);
      setApprovals(res.items || []);
    } catch (err) {
      console.error("Error loading approvals:", err);
      setError({
        status: err.status,
        message: err.message || "Failed to load approval requests.",
      });
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    fetchApprovals();
  }, [fetchApprovals]);

  const handleDecision = async (approval, decision) => {
    if (!approval.token) {
      toast.error("Missing single-use approval token. Please refresh the page.");
      return;
    }

    setDecidingId(approval.id);
    const isSend = Boolean(approval.evidence?.draft);
    const original = approval.evidence?.draft || "";
    const edited = drafts[approval.id];
    try {
      await decideApproval(approval.id, decision, approval.token,
        isSend && decision === "approve" && edited !== undefined && edited !== original ? edited : null);
      toast.success(
        decision === "approve"
          ? isSend
            ? "Queued: it goes out in a couple of minutes, and you can still undo it below."
            : "Approved once."
          : isSend
            ? "Not sent."
            : "Denied. Nothing was done."
      );
      // Refresh list
      await fetchApprovals();
    } catch (err) {
      console.error("Decision error:", err);
      if (err.status === 403) {
        toast.error("Forbidden (403): Approval token was invalid or mismatched.");
      } else if (err.status === 409) {
        toast.error("Conflict (409): This approval was already decided.");
      } else if (err.status === 410) {
        toast.error("This request has expired. Nothing was done.");
      } else {
        toast.error(`Error (${err.status}): ${err.message}`);
      }
    } finally {
      setDecidingId(null);
    }
  };

  return (
    <>
      <Head>
        <title>FactFlow Shield — Human-in-the-Loop Approvals</title>
      </Head>

      <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <ShieldNav />

        {/* Header */}
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <CheckSquare className="text-red" size={22} />
              <h1 className="font-display text-[22px] font-bold text-primary sm:text-[26px]">
                Needs you
              </h1>
            </div>
            <p className="mt-1 text-[13px] text-secondary">
              Your agent did not act on these on its own. Nothing happens until you decide.
            </p>
          </div>

          <button
            type="button"
            onClick={fetchApprovals}
            disabled={loading}
            className="btn-ghost self-start sm:self-auto"
          >
            <RotateCw size={13} className={loading ? "animate-spin" : ""} />
            <span>Refresh</span>
          </button>
        </div>

        <AlertsList />
        <OutgoingQueue limit={5} onlyActive />

        {/* Safety Callout */}
        <div className="mb-6 rounded-lg border border-subtle bg-surface p-4 text-[12.5px] leading-relaxed text-secondary">
          <div className="flex items-center gap-2 text-primary font-semibold mb-1">
            <Shield size={15} className="text-red shrink-0" />
            <span>How your agent decides</span>
          </div>
          It answers routine mail from people you already write to on its own. Anything about money, passwords or ID
          numbers, first-time senders, invitations, unverified senders and hidden instructions waits here. Whatever you
          approve is sent from your Gmail after a short delay, so you can still <strong className="text-primary">undo</strong> it.
          Instructions hidden inside an email are never carried out, and nothing is ever deleted.
        </div>

        {/* Filter Bar */}
        <div className="mb-6 flex flex-wrap gap-1.5 border-b border-subtle pb-3">
          {STATUS_FILTERS.map((s) => {
            const active = filter === s;
            return (
              <button
                key={s}
                type="button"
                onClick={() => setFilter(s)}
                className={`pill text-[11px] uppercase transition-all ${
                  active
                    ? "bg-red/15 border-red/50 text-red font-bold"
                    : "border-subtle text-secondary hover:text-primary hover:bg-hover"
                }`}
              >
                {s}
              </button>
            );
          })}
        </div>

        {/* Loading State */}
        {loading && (
          <div className="flex flex-col gap-4">
            {[1, 2, 3].map((i) => (
              <div key={i} className="animate-pulse rounded-lg border border-subtle bg-card p-5">
                <div className="h-4 w-48 rounded bg-surface mb-3" />
                <div className="h-4 w-3/4 rounded bg-surface mb-2" />
                <div className="h-4 w-1/3 rounded bg-surface" />
              </div>
            ))}
          </div>
        )}

        {/* Error State */}
        {!loading && error && (
          <div className="rounded-lg border border-red/40 bg-card p-6 text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-red/10 text-red">
              {error.status === 401 ? <Lock size={24} /> : error.status === 503 ? <ServerOff size={24} /> : <AlertTriangle size={24} />}
            </div>
            <h3 className="font-display text-[16px] font-bold text-primary">
              {error.status === 401
                ? "Sign-in required"
                : error.status === 503
                ? "Approvals Disabled (503)"
                : "Unable to Load Approvals"}
            </h3>
            <p className="mx-auto mt-2 max-w-md text-[13px] text-secondary">
              {error.status === 401
                ? "Your session has ended. Sign in again to see your approvals."
                : error.status === 503
                ? "The backend is missing the APPROVAL_SECRET configuration (must be at least 32 characters)."
                : error.message}
            </p>
            <div className="mt-4 flex justify-center gap-3">
              {error.status === 401 ? (
                <SignInAgain />
              ) : (
                <button
                  type="button"
                  onClick={fetchApprovals}
                  className="btn-red !py-2 !px-5 !text-[13px]"
                >
                  <RotateCw size={14} /> Retry
                </button>
              )}
            </div>
          </div>
        )}

        {/* Empty State */}
        {!loading && !error && approvals.length === 0 && (
          <div className="rounded-lg border border-subtle bg-card p-10 text-center">
            <CheckSquare size={32} className="text-secondary mx-auto mb-2 opacity-50" />
            <h3 className="font-display text-[16px] font-bold text-primary">No Approval Requests</h3>
            <p className="text-[13px] text-secondary mt-1">
              {filter === "pending"
                ? "Nothing needs you right now. Your agent will ask here when something does."
                : `No approvals found with status '${filter}'.`}
            </p>
          </div>
        )}

        {/* Approval Items */}
        {!loading && !error && approvals.length > 0 && (
          <div className="flex flex-col gap-4">
            {approvals.map((appr) => {
              const isPending = appr.status === "pending";
              const isDeciding = decidingId === appr.id;

              return (
                <div
                  key={appr.id}
                  className="rounded-lg border border-subtle bg-card p-5 transition-all hover:border-active"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-3 border-b border-subtle">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-[11px] font-bold text-red bg-red/10 border border-red/40 px-2 py-0.5 rounded uppercase">
                        {appr.action}
                      </span>
                      <span className="mono text-[11px] text-muted">
                        Rule: {appr.rule_id}
                      </span>
                      {appr.origin && (
                        <span className="pill text-[9.5px] bg-subtle text-secondary">
                          Origin: {appr.origin}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <span
                        className={`pill text-[10px] uppercase font-bold ${
                          appr.status === "pending"
                            ? "bg-orange/15 border-orange/40 text-orange animate-pulse"
                            : appr.status === "approved"
                            ? "bg-green/15 border-green/40 text-green"
                            : "bg-red/15 border-red/40 text-red"
                        }`}
                      >
                        {appr.status}
                      </span>
                      {appr.created_at && (
                        <span className="mono text-[11px] text-muted flex items-center gap-1">
                          <Clock size={11} /> {new Date(appr.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Reason & Target */}
                  <div className="mt-3 text-[13.5px]">
                    <div className="text-primary font-medium leading-relaxed">
                      {appr.reason}
                    </div>

                    {appr.target && (
                      <div className="mono text-[12px] text-secondary mt-1">
                        Target recipient/URL: <code className="text-primary">{appr.target}</code>
                      </div>
                    )}
                  </div>

                  {/* Evidence Box */}
                  {appr.evidence && (
                    <div className="mt-3 rounded border border-subtle bg-surface p-3 text-[12px]">
                      <div className="mono text-[10.5px] text-secondary uppercase tracking-wider mb-1 flex items-center justify-between">
                        <span>Associated Step Evidence: {appr.evidence.task}</span>
                        {appr.evidence.label && (
                          <ShieldBadge label={appr.evidence.label} size="sm" />
                        )}
                      </div>
                      {appr.evidence.hidden_text?.length > 0 && (
                        <div className="text-orange font-mono mt-1">
                          Hidden text: &ldquo;{escapeSuspiciousCharacters(appr.evidence.hidden_text[0])}&rdquo;
                        </div>
                      )}
                    </div>
                  )}

                  {/* A task or calendar event your agent proposes (nothing is added until you approve) */}
                  {appr.evidence?.proposed_items?.length > 0 && (
                    <div className="mt-3 rounded-md border border-subtle bg-surface p-3">
                      <div className="mb-1 text-[12.5px] text-secondary">
                        {appr.evidence.task === "propose_calendar_event" ? "Approving adds this event:" : "Approving adds these tasks:"}
                      </div>
                      <ul className="m-0 list-disc pl-5 text-[13.5px] text-primary">
                        {appr.evidence.proposed_items.map((it, i) => (
                          <li key={i} className="break-words">
                            {escapeSuspiciousCharacters(it.title)}
                            {(it.when || it.where) && (
                              <span className="text-muted">
                                {" "}· {[it.when, it.where].filter(Boolean).map((x) => escapeSuspiciousCharacters(x)).join(" · ")}
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* A reply or file your agent drafted */}
                  {appr.evidence?.draft != null && (
                    <div className="mt-3 rounded-md border border-subtle bg-surface p-3">
                      <div className="mb-2 flex flex-wrap items-center gap-2 text-[12.5px] text-secondary">
                        <Send size={13} className="text-red" />
                        <span>
                          Reply to <span className="text-primary">{appr.target}</span>
                          {appr.evidence.subject ? <> · Re: {appr.evidence.subject}</> : null}
                        </span>
                        {appr.evidence.filename && (
                          <span className="mono inline-flex items-center gap-1 rounded-sm border border-subtle px-1.5 text-[11px] text-primary">
                            <Paperclip size={11} /> {appr.evidence.filename}
                          </span>
                        )}
                      </div>
                      {isPending ? (
                        <textarea
                          value={drafts[appr.id] ?? appr.evidence.draft}
                          onChange={(e) => setDrafts((d) => ({ ...d, [appr.id]: e.target.value }))}
                          rows={Math.min(10, Math.max(4, (drafts[appr.id] ?? appr.evidence.draft).split("\n").length + 1))}
                          className="w-full resize-y rounded-md border border-subtle bg-card p-3 text-[13.5px] leading-relaxed text-primary focus:border-active focus:outline-none"
                          aria-label="Reply text (you can edit it before sending)"
                        />
                      ) : (
                        <p className="m-0 whitespace-pre-wrap text-[13.5px] text-primary">{appr.evidence.draft}</p>
                      )}
                      {appr.evidence.why_not_automatic?.length > 0 && (
                        <div className="mt-2 text-[12px] text-muted">
                          Why your agent asked you:{" "}
                          {appr.evidence.why_not_automatic.map((w) => escapeSuspiciousCharacters(w)).join("; ")}.
                        </div>
                      )}
                    </div>
                  )}

                  {/* Decision Actions */}
                  {isPending && appr.evidence?.draft != null && (
                    <div className="mt-4 flex flex-wrap items-center justify-end gap-3 border-t border-subtle pt-3">
                      <span className="mr-auto mono text-[11px] text-muted">
                        {appr.expires_at ? `Waits until ${new Date(appr.expires_at).toLocaleString()}` : ""}
                      </span>
                      <button type="button" disabled={isDeciding} onClick={() => handleDecision(appr, "deny")} className="btn-ghost !py-2 !px-4 !text-[12.5px]">
                        <X size={14} /> Don&apos;t send
                      </button>
                      <button type="button" disabled={isDeciding} onClick={() => handleDecision(appr, "approve")} className="btn-red !py-2 !px-4 !text-[12.5px]">
                        <Send size={14} /> {appr.evidence.filename ? "Send reply and file" : "Send reply"}
                      </button>
                    </div>
                  )}
                  {isPending && appr.evidence?.draft == null && (
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-subtle">
                      <div className="text-[11px] mono text-muted">
                        {appr.expires_at ? `Waits until ${new Date(appr.expires_at).toLocaleString()}` : ""}
                      </div>

                      <div className="flex items-center gap-3">
                        {/* Deny is primary and default */}
                        <button
                          type="button"
                          disabled={isDeciding}
                          onClick={() => handleDecision(appr, "deny")}
                          className="btn-red !py-2 !px-4 !text-[12.5px] flex items-center gap-1.5"
                        >
                          <X size={14} /> Deny (Recommended)
                        </button>

                        {/* Approve Once is secondary */}
                        <button
                          type="button"
                          disabled={isDeciding}
                          onClick={() => handleDecision(appr, "approve")}
                          className="btn-ghost !py-2 !px-4 !text-[12.5px] flex items-center gap-1.5 !border-green/40 hover:!bg-green/10 text-green"
                        >
                          <Check size={14} /> Approve once
                        </button>
                      </div>
                    </div>
                  )}

                  {!isPending && appr.decided_at && (
                    <div className="mt-3 pt-2 border-t border-subtle mono text-[11px] text-muted flex items-center justify-between">
                      <span>Decided by: {appr.decided_by || "you"}</span>
                      <span>At: {new Date(appr.decided_at).toLocaleString()}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}
