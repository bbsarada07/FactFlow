import { useCallback, useEffect, useState } from "react";
import Head from "next/head";
import { useRouter } from "next/router";
import { Check, ClipboardCheck, RotateCw, X } from "lucide-react";
import toast from "react-hot-toast";

import ShieldNav from "@/components/shield/ShieldNav";
import SignInAgain from "@/components/SignInAgain";
import { getReviewSet, makeReviewSetFromMyMail, rateReviewItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useT, tx } from "@/lib/i18n";

const SETS = [
  { id: "r2_drafts", label: "review.drafts" },
  { id: "r3_summaries", label: "review.summaries" },
];

/** The owner makes a set from their own mail (use a test Gmail account) and names up to 3 reviewers. */
function MakeSet({ set, onMade, replacing }) {
  const [reviewers, setReviewers] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const list = reviewers.split(/[\s,;]+/).filter(Boolean);
      const res = await makeReviewSetFromMyMail(set, list);
      toast.success(`Set made: ${res.items} emails.`);
      onMade();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} className="mt-4 rounded-md border border-subtle bg-card p-4 text-[13px]">
      <p className="text-primary">
        {replacing ? tx("Make this set again") : tx("Make this set")} from your own mail:{" "}
        {set === "r2_drafts" ? "the latest 50 reply drafts your agent wrote." : "the latest 20 emails your agent summarised."}
      </p>
      <p className="mt-1 text-muted">
        Use a test Gmail account. The reviewers you name will see these emails and what the agent wrote.
        {replacing ? " Making it again removes the ratings given so far." : ""}
      </p>
      <label htmlFor="reviewers" className="mt-3 block text-secondary">
        Second reviewer&apos;s email (up to 3, separated by commas)
      </label>
      <input
        id="reviewers"
        value={reviewers}
        onChange={(e) => setReviewers(e.target.value)}
        className="mt-1 w-full rounded-md border border-subtle bg-surface px-3 py-1.5 text-primary focus:border-active focus:outline-none"
        placeholder={tx("teammate@example.com")}
      />
      <button type="submit" disabled={busy} className="btn-red mt-3 !px-4 !py-2 !text-[13px]">
        {replacing ? tx("Make it again") : tx("Make the set")}
      </button>
    </form>
  );
}

function Results({ set, results }) {
  if (!results) return null;
  return (
    <div className="rounded-md border border-subtle bg-card p-4 text-[13px]" aria-live="polite">
      <p className="font-semibold text-primary">Results so far ({results.items} items)</p>
      {results.reviewers.length === 0 && <p className="mt-1 text-secondary">{tx("No ratings yet.")}</p>}
      <ul className="mt-1 text-secondary">
        {results.reviewers.map((r) => (
          <li key={r.reviewer}>
            {r.reviewer}: rated {r.rated}, {set === "r2_drafts" ? "usable" : "accurate"} {r.yes}
            {r.usable_pct != null ? ` (${r.usable_pct}%)` : ""}
          </li>
        ))}
      </ul>
      {set === "r3_summaries" && (
        <p className="mt-1 text-secondary">{tx("Rated accurate by two reviewers:")}{" "}<span className="text-primary">{results.accurate_by_two_reviewers}</span>{" "}
          (target 18 of 20, two different signed-in reviewers)
        </p>
      )}
      {!results.complete && <p className="mt-1 text-muted">{tx("Not complete yet: every item needs a rating.")}</p>}
    </div>
  );
}

/**
 * Human review of evaluation sets made from real runs: you rate each reply draft (usable or not) or each digest
 * summary (accurate or not). Ratings are stored against your own account; results are computed only from them.
 */
export default function ReviewPage() {
  const router = useRouter();
  const { user } = useAuth();
  const set = SETS.some((s) => s.id === router.query.set) ? router.query.set : "r2_drafts";
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [notes, setNotes] = useState({});
  const [busy, setBusy] = useState(null);
  const tr = useT();

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getReviewSet(set));
    } catch (err) {
      setData(null);
      setError(err);
    }
  }, [set]);

  useEffect(() => {
    if (router.isReady) load();
  }, [router.isReady, load]);

  const rate = async (item, rating) => {
    setBusy(item.id);
    try {
      await rateReviewItem(set, item.id, rating, notes[item.id] ?? data.mine?.[item.id]?.note ?? "");
      await load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(null);
    }
  };

  const items = data?.items || [];
  const rated = items.filter((i) => data?.mine?.[i.id]).length;

  return (
    <>
      <Head>
        <title>Review · FactFlow</title>
      </Head>
      <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <ShieldNav />
        <h1 className="flex items-center gap-2 font-display text-[22px] font-bold text-primary">
          <ClipboardCheck size={20} className="text-red" aria-hidden="true" /> {tr("review.title")}
        </h1>
        <p className="mt-1 text-[13.5px] text-secondary">
          {tr("review.intro")}{user?.email ? ` (${user.email})` : ""}
        </p>

        <nav className="mt-4 flex flex-wrap gap-2" aria-label={tx("Review sets")}>
          {SETS.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => router.replace({ pathname: "/review", query: { set: s.id } }, undefined, { shallow: true })}
              aria-current={s.id === set ? "page" : undefined}
              className={`rounded-md border px-3 py-1.5 text-[13px] ${
                s.id === set ? "border-active bg-card text-primary" : "border-transparent text-secondary hover:bg-hover"
              }`}
            >
              {tr(s.label)}
            </button>
          ))}
        </nav>

        {((error && error.status === 404) || data?.owner || (data && set === "r2_drafts")) && (
          <MakeSet set={set} onMade={load} replacing={Boolean(data?.owner)} />
        )}

        {error && (
          <div className="mt-5 rounded-lg border border-subtle bg-card p-6 text-center" role="alert">
            <p className="text-[13.5px] text-secondary">
              {error.status === 404 ? tr("review.notGenerated") : error.message}
            </p>
            <div className="mt-3 flex justify-center">
              {error.status === 401 ? (
                <SignInAgain />
              ) : (
                <button type="button" onClick={load} className="btn-red !px-4 !py-2 !text-[13px]">
                  <RotateCw size={14} /> {tr("common.tryAgain")}
                </button>
              )}
            </div>
          </div>
        )}

        {data && (
          <div className="mt-5 flex flex-col gap-4">
            <p className="text-[13.5px] text-primary">
              {data.question} <span className="text-muted">{tr("review.rated", { n: rated, total: items.length })}</span>
            </p>
            <Results set={set} results={data.results} />
            {items.map((item, n) => {
              const mine = data.mine?.[item.id]?.rating;
              const output = item.draft ?? item.summary ?? "";
              return (
                <article key={item.id} className="rounded-lg border border-subtle bg-card p-4">
                  <header className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 className="text-[14px] font-semibold text-primary">
                      {n + 1}. {item.subject || item.id}
                    </h2>
                    {item.from && <span className="mono text-[11.5px] text-muted">{item.from}</span>}
                  </header>
                  <details className="mt-2">
                    <summary className="cursor-pointer text-[12.5px] text-secondary">{tr("review.theEmail")}</summary>
                    <p className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap break-words text-[12.5px] text-secondary">
                      {item.email_text}
                    </p>
                  </details>
                  <div className="mt-2 rounded-md border border-subtle bg-surface p-3">
                    <p className="mb-1 text-[11.5px] text-muted">
                      {set === "r2_drafts" ? tr("review.draft") : tr("review.summary")}
                    </p>
                    <p className="whitespace-pre-wrap break-words text-[13.5px] text-primary">
                      {output || "(the agent produced nothing for this email)"}
                    </p>
                    {item.waiting_for_owner != null && (
                      <p className="mt-1 text-[12px] text-muted">
                        {item.waiting_for_owner ? tx("Held for your approval, not sent.") : tx("Not held for approval.")}
                      </p>
                    )}
                  </div>
                  <label className="mt-2 block text-[12px] text-secondary" htmlFor={`note-${item.id}`}>
                    {tr("review.note")}
                  </label>
                  <input
                    id={`note-${item.id}`}
                    maxLength={500}
                    value={notes[item.id] ?? data.mine?.[item.id]?.note ?? ""}
                    onChange={(e) => setNotes((x) => ({ ...x, [item.id]: e.target.value }))}
                    className="mt-1 w-full rounded-md border border-subtle bg-card px-3 py-1.5 text-[13px] text-primary focus:border-active focus:outline-none"
                  />
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy === item.id}
                      onClick={() => rate(item, "yes")}
                      aria-pressed={mine === "yes"}
                      className={`btn-ghost !px-4 !py-2 !text-[13px] ${mine === "yes" ? "!border-green !text-green" : ""}`}
                    >
                      <Check size={14} /> {data.yes}
                    </button>
                    <button
                      type="button"
                      disabled={busy === item.id}
                      onClick={() => rate(item, "no")}
                      aria-pressed={mine === "no"}
                      className={`btn-ghost !px-4 !py-2 !text-[13px] ${mine === "no" ? "!border-red !text-red" : ""}`}
                    >
                      <X size={14} /> {data.no}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}
