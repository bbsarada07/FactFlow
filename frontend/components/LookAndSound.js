import { useEffect, useState } from "react";

import { startDemoGuide } from "@/components/DemoGuide";
import { replayOnboarding } from "@/components/Onboarding";
import { buzz, setSoundEnabled, soundEnabled, speak } from "@/lib/alerts";
import { LanguageSwitch, useLang } from "@/lib/i18n";

/** Settings: interface language, sound and voice warnings, and the welcome tour. */
export default function LookAndSound() {
  const { lang, t } = useLang();
  const [sound, setSound] = useState(true);
  useEffect(() => setSound(soundEnabled()), []);

  const toggle = (on) => {
    setSound(on);
    setSoundEnabled(on);
    if (on) {
      buzz();
      speak(t("alert.falseClaim"), lang);
    }
  };

  return (
    <div className="flex flex-col gap-4 text-[13.5px]">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-secondary">{t("lang.label")}</span>
        <LanguageSwitch />
      </div>
      <label className="flex items-start gap-3">
        <input type="checkbox" checked={sound} onChange={(e) => toggle(e.target.checked)} className="mt-1 h-4 w-4" />
        <span>
          <span className="text-primary">{t("alert.sound")}</span>
          <span className="block text-[12.5px] text-muted">{t("alert.soundHelp")}</span>
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={replayOnboarding} className="btn-ghost !px-4 !py-2 !text-[13px]">
          {t("onb.replay")}
        </button>
        <button type="button" onClick={startDemoGuide} className="btn-ghost !px-4 !py-2 !text-[13px]">
          {t("guide.start")}
        </button>
      </div>
    </div>
  );
}
