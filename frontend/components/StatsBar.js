import CountUp from "react-countup";
import { tx } from "@/lib/i18n";

function Stat({ value, suffix = "", label, sub }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-2 py-4 text-center sm:py-5">
      <div className="font-display text-[28px] font-bold leading-none text-red sm:text-[40px]" style={{ textShadow: "0 0 30px rgba(225,29,46,0.35)" }}>
        {value == null ? "—" : <CountUp end={value} duration={1.6} separator="," preserveValue />}
        {value != null && suffix}
      </div>
      <div className="mt-2 text-[11px] font-semibold text-secondary sm:text-[12px]">{label}</div>
      {sub && <div className="mono mt-0.5 text-[10.5px] text-muted">{sub}</div>}
    </div>
  );
}

export default function StatsBar({ stats }) {
  return (
    <div
      className="sticky z-30 border-b border-subtle bg-surface"
      style={{ top: "var(--nav-height)", background: "rgba(255,255,255,0.9)", backdropFilter: "blur(16px)" }}
    >
      <div className="mx-auto flex max-w-6xl divide-x divide-[var(--border-subtle)]">
        <Stat value={stats?.claims_today} label={tx("Your checks today")} sub={stats ? tx("{n} in total, with examples", { n: stats.total_claims.toLocaleString() }) : null} />
        <Stat value={stats?.false_or_misleading_pct} suffix="%" label={tx("False / misleading")} sub={tx("share of all verdicts")} />
        <Stat value={stats?.critical_threats} label={tx("Critical threats")} sub={tx("harm level critical")} />
      </div>
    </div>
  );
}
