import { Mail, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { getAgentStatus, getMailStatus } from "@/lib/api";
import { tx } from "@/lib/i18n";

/** Tells the user when their agent is paused (kill switch, Stop everything or the behaviour monitor), or when Gmail
 *  is not connected. A read-only connection is a deliberate least-privilege choice, so it gets no warning here. */
export default function GmailBanner() {
  const [gmail, setGmail] = useState(null);
  const [pause, setPause] = useState(null);

  useEffect(() => {
    getMailStatus().then((m) => setGmail(m.gmail)).catch(() => {});
    getAgentStatus().then(setPause).catch(() => {});
  }, []);

  if (pause?.paused) {
    return (
      <div className="mb-6 flex flex-col gap-3 rounded-lg border p-4 sm:flex-row sm:items-center sm:justify-between" role="status"
        style={{ borderColor: "rgba(225,29,46,0.5)", background: "rgba(225,29,46,0.07)" }}>
        <div className="flex items-start gap-3 text-[13.5px] text-secondary">
          <ShieldAlert size={18} className="mt-0.5 shrink-0 text-red" />
          <span>
            <span className="font-semibold text-primary">{tx("Your agent is paused")}</span>
            {pause.scope === "global" ? " for everyone by an admin" : ""}: {pause.reason}. It still checks and quarantines
            mail, but sends nothing on its own.
          </span>
        </div>
        {pause.scope === "user" && (
          <Link href="/settings" className="btn-red shrink-0 !py-2 !px-4 !text-[13px]">{tx("Review and resume")}</Link>
        )}
      </div>
    );
  }

  if (!gmail || gmail.status === "connected") return null;
  const text = gmail.reconnect_required
    ? tx("Google ended FactFlow's access to your Gmail. Reconnect to keep your agent working.")
    : tx("Connect your Gmail and your agent checks every new email, answers routine ones and asks you about anything risky.");

  return (
    <div className="mb-6 flex flex-col gap-3 rounded-lg border p-4 sm:flex-row sm:items-center sm:justify-between"
      style={{ borderColor: "rgba(225,29,46,0.4)", background: "rgba(225,29,46,0.05)" }}>
      <div className="flex items-start gap-3 text-[13.5px] text-secondary">
        <Mail size={18} className="mt-0.5 shrink-0 text-red" />
        <span>{text}</span>
      </div>
      <Link href="/settings" className="btn-red shrink-0 !py-2 !px-4 !text-[13px]">
        {gmail.reconnect_required ? tx("Reconnect Gmail") : tx("Connect Gmail")}
      </Link>
    </div>
  );
}
