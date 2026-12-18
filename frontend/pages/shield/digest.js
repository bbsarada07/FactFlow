import { useCallback, useEffect, useState } from "react";
import Head from "next/head";
import Link from "next/link";
import { ExternalLink, Newspaper, RotateCw } from "lucide-react";

import ShieldBadge from "@/components/shield/ShieldBadge";
import ShieldNav from "@/components/shield/ShieldNav";
import SignInAgain from "@/components/SignInAgain";
import { getDigest } from "@/lib/api";
import { escapeSuspiciousCharacters } from "@/lib/shieldApi";
import { useLang } from "@/lib/i18n";

const RANGES = [
  { hours: 24, label: "digest.24h" },
  { hours: 72, label: "digest.3d" },
  { hours: 168, label: "digest.7d" },
];

const VERDICT_STYLE = {
  TRUE: "text-green border-green/40 bg-green/10",
  FALSE: "text-red border-red/40 bg-red/10",
  MISLEADING: "text-orange border-orange/40 bg-orange/10",
};

function scoreStyle(score) {
  if (score >= 70) return "text-red border-red/40 bg-red/10";
  if (score >= 30) return "text-orange border-orange/40 bg-orange/10";
  return "text-green border-green/40 bg-green/10";
}

/** The fact-checked digest: each unread email with a summary, a phishing score and its checked claims. */
export default function DigestPage() {
  const [hours, setHours] = useState(24);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const { t: tr } = useLang();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await getDigest(hours));
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [hours]);

  useEffect(() => {
    load();
  }, [load]);

  const t = (s) => escapeSuspiciousCharacters(s || "");

  return (
    <>
      <Head>
        <title>Digest · FactFlow</title>
      </Head>
      <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <ShieldNav />
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="flex items-center gap-2 font-display text-[22px] font-bold text-primary">
              <Newspaper size={20} className="text-red" aria-hidden="true" /> {tr("digest.title")}
            </h1>
            <p className="mt-1 max-w-2xl text-[13.5px] text-secondary">
              {tr("digest.intro")}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label htmlFor="range" className="text-[12.5px] text-secondary">
              {tr("digest.show")}
            </label>
            <select
              id="range"
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
              className="rounded-md border border-subtle bg-card px-2 py-1.5 text-[13px] text-primary"
            >
              {RANGES.map((r) => (
                <option key={r.hours} value={r.hours}>
                  {tr(r.label)}
                </option>
              ))}
            </select>
          </div>
        </div>

        {loading && <p className="text-secondary" aria-busy="true">{tr("common.loading")}</p>}

        {!loading && error && (
          <div className="rounded-lg border border-subtle bg-card p-6 text-center" role="alert">
            <p className="text-[13.5px] text-secondary">{error.message}</p>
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

        {!loading && !error && data && (
          <>
            <div className="mb-4 flex flex-wrap gap-2 text-[12.5px]" aria-live="polite">
              <span className="pill border-subtle text-secondary">{tr("digest.emails", { n: data.count })}</span>
              <span className="pill border-red/40 text-red">{tr("digest.dangerous", { n: data.counts.dangerous })}</span>
              <span className="pill border-orange/40 text-orange">{tr("digest.suspicious", { n: data.counts.suspicious })}</span>
              <span className="pill border-subtle text-secondary">{tr("digest.claims", { n: data.counts.claims_checked })}</span>
              {data.unread_filter !== "gmail" && (
                <span className="text-muted">{tr("digest.noUnreadInfo")}</span>
              )}
            </div>

            {data.entries.length === 0 && (
              <div className="rounded-lg border border-subtle bg-card p-8 text-center text-[13.5px] text-secondary">
                {tr("digest.empty")}{" "}
                <Link href="/shield" className="text-red hover:underline">
                  {tr("digest.openInbox")}
                </Link>
              </div>
            )}

            <ol className="flex flex-col gap-3">
              {data.entries.map((x) => (
                <li key={x.email_id} className="rounded-lg border border-subtle bg-card p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <h2 className="break-words text-[14.5px] font-semibold text-primary">{t(x.subject)}</h2>
                      <p className="mono break-all text-[11.5px] text-muted">{t(x.from)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`mono rounded border px-2 py-0.5 text-[12px] font-bold ${scoreStyle(x.phishing_score)}`}
                        title={tr("digest.score")}
                      >
                        {x.phishing_score}/100
                      </span>
                      <ShieldBadge label={x.label} size="sm" />
                    </div>
                  </div>
                  <p className="mt-2 break-words text-[13.5px] text-primary">{t(x.summary)}</p>
                  {x.summary_source === "subject_only" && (
                    <p className="text-[11.5px] text-muted">{tr("digest.subjectOnly")}</p>
                  )}
                  {x.reasons.length > 0 && x.phishing_score >= 30 && (
                    <ul className="mt-2 list-disc pl-5 text-[12.5px] text-secondary">
                      {x.reasons.map((r, i) => (
                        <li key={i}>{t(r)}</li>
                      ))}
                    </ul>
                  )}
                  {x.claims.length > 0 && (
                    <div className="mt-3 rounded-md border border-subtle bg-surface p-3">
                      <p className="mb-1 text-[11.5px] uppercase tracking-wide text-muted">{tr("digest.claimsChecked")}</p>
                      <ul className="flex flex-col gap-2">
                        {x.claims.map((c, i) => (
                          <li key={i} className="text-[13px]">
                            <span
                              className={`mono mr-2 rounded border px-1.5 text-[11px] font-bold ${
                                VERDICT_STYLE[c.verdict] || "border-subtle text-secondary"
                              }`}
                            >
                              {c.verdict}
                            </span>
                            <span className="break-words text-primary">{t(c.claim)}</span>
                            {c.link && (
                              <a href={c.link} className="ml-2 text-[12px] text-red hover:underline">
                                {tr("digest.why")}
                              </a>
                            )}
                            {c.sources.length > 0 ? (
                              <div className="mt-0.5 flex flex-wrap gap-x-3 text-[12px] text-secondary">
                                {c.sources.map((s, j) => (
                                  <a
                                    key={j}
                                    href={s.url}
                                    target="_blank"
                                    rel="noopener noreferrer nofollow"
                                    className="inline-flex items-center gap-1 hover:text-primary hover:underline"
                                  >
                                    {t(s.name)} <ExternalLink size={11} aria-hidden="true" />
                                  </a>
                                ))}
                              </div>
                            ) : (
                              <div className="mt-0.5 text-[12px] text-muted">{tr("digest.noSources")}</div>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="mt-3 flex flex-wrap gap-3 text-[12.5px]">
                    <Link href={`/shield/report/${x.email_id}`} className="text-red hover:underline">
                      {tr("digest.report")}
                    </Link>
                    {x.gmail_url && (
                      <a href={x.gmail_url} target="_blank" rel="noopener noreferrer" className="text-secondary hover:text-primary hover:underline">
                        {tr("digest.openGmail")}
                      </a>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </>
  );
}
