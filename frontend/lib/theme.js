export const VERDICTS = {
  FALSE: {
    label: "FALSE",
    color: "#e11d2e",
    text: "#fff",
    gradient: "linear-gradient(135deg, rgba(225,29,46,0.15), transparent)",
    soft: "rgba(225,29,46,0.12)",
  },
  TRUE: {
    label: "TRUE",
    color: "#16a34a",
    text: "#04140b",
    gradient: "linear-gradient(135deg, rgba(22,163,74,0.12), transparent)",
    soft: "rgba(22,163,74,0.12)",
  },
  MISLEADING: {
    label: "MISLEADING",
    color: "#ea580c",
    text: "#fff",
    gradient: "linear-gradient(135deg, rgba(234,88,12,0.12), transparent)",
    soft: "rgba(234,88,12,0.12)",
  },
  UNVERIFIED: {
    label: "UNVERIFIED",
    color: "#71717a",
    text: "#fff",
    gradient: "linear-gradient(135deg, rgba(113,113,122,0.08), transparent)",
    soft: "rgba(113,113,122,0.12)",
  },
  SATIRE: {
    label: "SATIRE",
    color: "#B04FD0",
    text: "#fff",
    gradient: "linear-gradient(135deg, rgba(156,39,176,0.12), transparent)",
    soft: "rgba(156,39,176,0.14)",
  },
};

export const verdictStyle = (v) => VERDICTS[v] || VERDICTS.UNVERIFIED;

export const HARM_COLORS = {
  VIOLENCE: "#e11d2e",
  HEALTH: "#ea580c",
  COMMUNAL: "#B04FD0",
  ELECTORAL: "#2563eb",
  FINANCIAL: "#E8B400",
  REPUTATIONAL: "#00B8D4",
  NONE: "#71717a",
};

export const LEVEL_COLORS = {
  CRITICAL: "#e11d2e",
  HIGH: "#ea580c",
  MEDIUM: "#E8B400",
  LOW: "#16a34a",
};

export const TIER_COLORS = { 1: "#16a34a", 2: "#2563eb", 3: "#ea580c", 4: "#e11d2e" };

export const PLATFORM_ICONS = {
  whatsapp: "📱",
  twitter: "🐦",
  x: "🐦",
  instagram: "📸",
  facebook: "📘",
  youtube: "▶️",
  news: "📰",
  extension: "🧩",
  web: "🌐",
};

export const platformIcon = (p) => PLATFORM_ICONS[(p || "web").toLowerCase()] || "🌐";

export const LANGUAGES = [
  { code: "auto", label: "Auto" },
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "mr", label: "मराठी" },
  { code: "bn", label: "বাংলা" },
  { code: "ta", label: "தமிழ்" },
  { code: "te", label: "తెలుగు" },
  { code: "gu", label: "ગુજરાતી" },
  { code: "kn", label: "ಕನ್ನಡ" },
  { code: "ml", label: "മലയാളം" },
  { code: "pa", label: "ਪੰਜਾਬੀ" },
  { code: "ur", label: "اردو" },
];

export const EASE = [0.25, 0.46, 0.45, 0.94];

export function timeAgo(iso) {
  if (!iso) return "";
  const secs = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (secs < 45) return "just now";
  const units = [
    ["y", 31536000],
    ["mo", 2592000],
    ["d", 86400],
    ["h", 3600],
    ["m", 60],
  ];
  for (const [label, size] of units) {
    if (secs >= size) return `${Math.floor(secs / size)}${label} ago`;
  }
  return "1m ago";
}

export function formatClock(ms) {
  const total = Math.floor((ms || 0) / 1000);
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

export function formatDate(iso) {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
