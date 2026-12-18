import { useEffect, useRef } from "react";

import { UI_LANGUAGES, translate, useLang } from "@/lib/i18n";

const KEY = "ff_sound_alerts";

/** Sound and voice warnings are on unless the user turned them off in Settings. */
export function soundEnabled() {
  try {
    return window.localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function setSoundEnabled(on) {
  try {
    window.localStorage.setItem(KEY, on ? "on" : "off");
  } catch {
    /* private mode */
  }
}

/** A short two-tone buzzer (Web Audio; no file to download). Browsers allow it after the user has interacted. */
export function buzz() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    [0, 0.28].forEach((at, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "square";
      osc.frequency.value = i ? 520 : 880;
      gain.gain.setValueAtTime(0.0001, ctx.currentTime + at);
      gain.gain.exponentialRampToValueAtTime(0.15, ctx.currentTime + at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + at + 0.22);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + at);
      osc.stop(ctx.currentTime + at + 0.24);
    });
    setTimeout(() => ctx.close(), 900);
  } catch {
    /* no audio device */
  }
}

/** Speak a warning in the interface language (uses a matching system voice when the device has one). */
export function speak(text, lang) {
  try {
    if (!("speechSynthesis" in window)) return false;
    const code = (UI_LANGUAGES.find((l) => l.code === lang) || UI_LANGUAGES[0]).speech;
    const u = new SpeechSynthesisUtterance(text);
    u.lang = code;
    const voice = window.speechSynthesis.getVoices().find((v) => v.lang && v.lang.toLowerCase().startsWith(code.slice(0, 2)));
    if (voice) u.voice = voice;
    u.rate = 0.95;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
    return true;
  } catch {
    return false;
  }
}

/** Which warning, if any, a result deserves. */
export function alertKey({ label, verdict }) {
  if (label === "DANGEROUS") return "alert.dangerEmail";
  if (label === "SUSPICIOUS") return "alert.suspiciousEmail";
  if (verdict === "FALSE") return "alert.falseClaim";
  if (verdict === "MISLEADING") return "alert.misleadingClaim";
  return null;
}

/** Buzz and speak once when a dangerous/false result first appears (if the user has not turned cues off). */
export function useResultAlert(result) {
  const { lang } = useLang();
  const done = useRef(null);
  const key = result ? alertKey(result) : null;
  const id = result?.id;
  useEffect(() => {
    if (!key || done.current === `${id}:${key}` || !soundEnabled()) return;
    done.current = `${id}:${key}`;
    if (key === "alert.dangerEmail" || key === "alert.falseClaim") buzz();
    speak(translate(lang, key), lang);
  }, [key, id, lang]);
  return key;
}
