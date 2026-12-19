import { CheckCircle2, AlertTriangle, ShieldAlert, ShieldCheck, Shield } from "lucide-react";
import { txWord } from "@/lib/i18n";

export const SHIELD_COLORS = {
  SAFE: {
    color: "#16a34a",
    bg: "rgba(22,163,74, 0.12)",
    border: "rgba(22,163,74, 0.4)",
    glow: "0 0 16px rgba(22,163,74, 0.25)",
    text: "#04140b",
    icon: ShieldCheck,
  },
  SUSPICIOUS: {
    color: "#ea580c",
    bg: "rgba(234,88,12, 0.12)",
    border: "rgba(234,88,12, 0.4)",
    glow: "0 0 16px rgba(234,88,12, 0.25)",
    text: "#fff",
    icon: AlertTriangle,
  },
  DANGEROUS: {
    color: "#e11d2e",
    bg: "rgba(225,29,46, 0.14)",
    border: "rgba(225,29,46, 0.45)",
    glow: "0 0 18px rgba(225,29,46, 0.3)",
    text: "#fff",
    icon: ShieldAlert,
  },
  UNKNOWN: {
    color: "#71717a",
    bg: "rgba(113,113,122, 0.12)",
    border: "rgba(113,113,122, 0.3)",
    glow: "none",
    text: "#fff",
    icon: Shield,
  },
};

export default function ShieldBadge({ label = "SAFE", size = "md", showIcon = true, pulse = false }) {
  const norm = (label || "UNKNOWN").toUpperCase();
  const theme = SHIELD_COLORS[norm] || SHIELD_COLORS.UNKNOWN;
  const Icon = theme.icon;

  const isLg = size === "lg";
  const isSm = size === "sm";

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-mono font-bold rounded-full transition-all ${
        pulse && norm === "DANGEROUS" ? "animate-pulse" : ""
      }`}
      style={{
        background: theme.bg,
        color: theme.color,
        border: `1px solid ${theme.border}`,
        boxShadow: theme.glow,
        fontSize: isLg ? "13px" : isSm ? "10px" : "11px",
        padding: isLg ? "6px 14px" : isSm ? "2px 8px" : "4px 10px",
      }}
    >
      {showIcon && <Icon size={isLg ? 15 : isSm ? 11 : 13} className="shrink-0" />}
      <span>{txWord(norm)}</span>
    </span>
  );
}

export function ActionBadge({ decision }) {
  const map = {
    ALLOW: { c: "#16a34a", bg: "rgba(22,163,74,0.1)", b: "rgba(22,163,74,0.3)" },
    REQUIRE_APPROVAL: { c: "#ea580c", bg: "rgba(234,88,12,0.1)", b: "rgba(234,88,12,0.3)" },
    BLOCK: { c: "#e11d2e", bg: "rgba(225,29,46,0.1)", b: "rgba(225,29,46,0.3)" },
  };
  const d = map[decision] || { c: "#71717a", bg: "rgba(113,113,122,0.1)", b: "rgba(113,113,122,0.2)" };

  return (
    <span
      className="mono inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase"
      style={{ color: d.c, background: d.bg, border: `1px solid ${d.b}` }}
    >
      {decision}
    </span>
  );
}
