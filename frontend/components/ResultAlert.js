import { AlertTriangle, Volume2 } from "lucide-react";

import { speak, useResultAlert } from "@/lib/alerts";
import { useLang } from "@/lib/i18n";

/**
 * The visual warning for a dangerous email or a false/misleading claim, with the buzzer and spoken warning
 * (useResultAlert). role="alert" makes screen readers announce it too. Renders nothing for safe results.
 */
export default function ResultAlert({ id, label, verdict }) {
  const { lang, t } = useLang();
  const key = useResultAlert({ id, label, verdict });
  if (!key) return null;
  const danger = key === "alert.dangerEmail" || key === "alert.falseClaim";
  return (
    <div
      role="alert"
      className={`mb-4 flex flex-wrap items-center gap-3 rounded-md border p-3 text-[14px] font-medium ${
        danger ? "border-red/60 bg-red/10 text-red" : "border-orange/60 bg-orange/10 text-orange"
      }`}
    >
      <AlertTriangle size={18} aria-hidden="true" className={danger ? "animate-pulse" : ""} />
      <span className="min-w-[200px] flex-1">{t(key)}</span>
      <button
        type="button"
        onClick={() => speak(t(key), lang)}
        className="inline-flex items-center gap-1 rounded border border-current px-2 py-1 text-[12px]"
      >
        <Volume2 size={13} aria-hidden="true" /> {t("alert.replay")}
      </button>
    </div>
  );
}
