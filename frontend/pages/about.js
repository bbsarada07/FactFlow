import { motion } from "framer-motion";
import { Building2, Cpu, Landmark, Newspaper, Repeat, Server, Users, Zap } from "lucide-react";
import Head from "next/head";
import Link from "next/link";
import { useEffect, useState } from "react";

import ArchitectureDiagram from "@/components/ArchitectureDiagram";
import { api } from "@/lib/api";
import { EASE } from "@/lib/theme";
import { tx, uiLang } from "@/lib/i18n";

const reveal = {
  hidden: { opacity: 0, y: 30 },
  show: (i = 0) => ({ opacity: 1, y: 0, transition: { duration: 0.6, delay: i * 0.1, ease: EASE } }),
};

function SectionHeader({ kicker, title, children }) {
  return (
    <motion.div variants={reveal} initial="hidden" whileInView="show" viewport={{ once: true, margin: "-80px" }} className="mb-12 max-w-2xl">
      <div className="mono mb-4 text-[11px] text-red">{kicker}</div>
      <h2 className="m-0 font-display font-semibold leading-tight" style={{ fontSize: "clamp(30px, 5vw, 46px)" }}>
        {title}
      </h2>
      {children && <p className="mt-4 text-[16px] leading-relaxed text-secondary">{children}</p>}
    </motion.div>
  );
}

const PIPELINE_FACTS = [
  ["6", "fact-check agents"],
  ["6", "email detectors"],
  ["4", "live evidence sources"],
  ["0", "steps taken from email text"],
];

const REVENUE_CACHE = {};
// Built once per interface language, so its text follows the language switch.
const REVENUE = () => (REVENUE_CACHE[uiLang()] ||= ([
  {
    icon: Users,
    color: "#16a34a",
    title: "Citizens",
    price: tx("Free · ₹99/yr Family Shield"),
    body: tx("Verification, the Chrome extension and WhatsApp replies stay free. A family plan adds priority checks and alerts for elderly relatives."),
  },
  {
    icon: Newspaper,
    color: "#2563eb",
    title: tx("Newsrooms & fact-checkers"),
    price: tx("Usage-based API"),
    body: tx("A triage queue that surfaces viral, harm-scored claims first, with evidence already gathered before a person starts the debunk."),
  },
  {
    icon: Building2,
    color: "#ea580c",
    title: tx("Platforms & telcos"),
    price: tx("Annual T&S licence"),
    body: tx("Trust & safety dashboards with rumour alerts by region, language and harm type, before content goes viral."),
  },
  {
    icon: Landmark,
    color: "#B04FD0",
    title: tx("Government & NGOs"),
    price: tx("Programme contracts"),
    body: tx("Election-integrity and public-health early warning, with priority on violence- and communal-risk rumours."),
  },
]));
// Market sizes are planning estimates; no figure is shown until it has a cited source.
const MARKET_CACHE = {};
// Built once per interface language, so its text follows the language switch.
const MARKET = () => (MARKET_CACHE[uiLang()] ||= ([
  { tag: "TAM", basis: tx("Indian WhatsApp users × the ₹99/yr Family Shield plan") },
  { tag: "SAM", basis: tx("The share of those users who regularly forward news") },
  { tag: "SOM", basis: tx("The share of SAM we could reach within three years") },
]));
export default function AboutPage() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    api("/health")
      .then((r) => setHealth(r.data))
      .catch(() => {});
  }, []);

  const models = health?.models || { nano: "openai/gpt-oss-20b", ultra: "openai/gpt-oss-120b" };

  const STACK = [
    {
      icon: Cpu,
      color: "#2563eb",
      title: tx("Fast tier · Nano"),
      model: models.nano,
      body: tx("Runs Intake, Source Tracer, Explainer and Harm Assessor. Structured JSON in about a second per call keeps the full pipeline under a minute."),
    },
    {
      icon: Zap,
      color: "#e11d2e",
      title: tx("Deep tier · Ultra"),
      model: models.ultra,
      body: tx("Escalated only when confidence drops below 85% or a claim is CRITICAL. Breaks the claim into sub-claims and hunts for contradictions."),
    },
    {
      icon: Server,
      color: "#16a34a",
      title: tx("Groq inference"),
      model: tx("OpenAI-compatible API"),
      body: tx("Low-latency LPU inference behind a standard chat-completions API. The explainer and harm agents run in parallel to cut wall-clock time."),
    },
    {
      icon: Repeat,
      color: "#ea580c",
      title: "Provider-agnostic",
      model: tx("Swap via .env"),
      body: tx("Point the base URL and model names at any OpenAI-compatible endpoint, such as NVIDIA Nemotron on Nebius, without touching agent code."),
    },
  ];

  return (
    <>
      <Head>
        <title>How it works — FactFlow</title>
      </Head>

      {/* 1 — The problem */}
      <section
        className="relative flex min-h-[calc(100vh-var(--nav-height))] items-center justify-center overflow-hidden px-4 text-center"
        style={{ background: "radial-gradient(ellipse 60% 50% at 50% 50%, rgba(225,29,46,0.07), transparent 70%)" }}
      >
        <div>
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mono mb-6 text-[11px] text-red">{tx("The problem")}</motion.div>
          <div className="font-display font-bold leading-none text-primary" style={{ fontSize: "clamp(44px, 11vw, 132px)", textShadow: "0 0 60px rgba(225,29,46,0.25)" }}>{tx("One forward")}<span className="text-red">.</span>
          </div>
          <motion.p
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.8, duration: 0.6 }}
            className="mx-auto mt-8 max-w-xl text-[18px] leading-relaxed text-secondary sm:text-[20px]"
          >
{tx("A single false forward can spread through WhatsApp groups long before a fact-check is published.")}
</motion.p>
        </div>
      </section>

      {/* 2 — Architecture */}
      <section id="how-it-works" className="mx-auto max-w-7xl scroll-mt-16 px-4 py-24">
        <SectionHeader kicker={tx("How it works")} title={tx("One agent. Everything you read and send, checked.")}>{tx("FactFlow fact-checks what you are asked to believe and shields what you are asked to do. Pick a flow below: each step lights up in order with a note on what happens. Click any box to jump to it.")}</SectionHeader>
        <motion.div
          variants={reveal}
          initial="hidden"
          whileInView="show"
          viewport={{ once: true }}
          className="rounded-lg border border-subtle bg-surface p-4 sm:p-6"
        >
          <ArchitectureDiagram />
        </motion.div>
        <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
          {PIPELINE_FACTS.map(([n, label], i) => (
            <motion.div
              key={label}
              custom={i}
              variants={reveal}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true }}
              className="rounded-md border border-subtle bg-card p-4"
            >
              <div className="font-display text-[28px] font-bold text-primary">{n}</div>
              <div className="mono text-[11px] text-secondary">{label}</div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* 3 — Inference stack */}
      <section className="mx-auto max-w-6xl px-4 py-24">
        <SectionHeader kicker={tx("Inference stack")} title={tx("Fast where it can be. Deep where it must be.")}>
          Two model tiers on Groq. The small model handles most of the work; the large one is only called when it can change the
          outcome.
        </SectionHeader>
        <div className="grid gap-4 md:grid-cols-2">
          {STACK.map((c, i) => (
            <motion.div
              key={c.title}
              custom={i}
              variants={reveal}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-60px" }}
              whileHover={{ scale: 1.01 }}
              className="glass rounded-lg p-6"
            >
              <div className="mb-5 flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-md" style={{ background: `${c.color}18`, border: `1px solid ${c.color}44` }}>
                  <c.icon size={20} style={{ color: c.color }} />
                </span>
                <div>
                  <div className="font-display text-[18px] font-semibold">{c.title}</div>
                  <div className="mono text-[11.5px]" style={{ color: c.color }}>
                    {c.model}
                  </div>
                </div>
              </div>
              <p className="m-0 text-[14.5px] leading-relaxed text-secondary">{c.body}</p>
            </motion.div>
          ))}
        </div>
      </section>

      {/* 4 — Business model */}
      <section className="mx-auto max-w-6xl px-4 pb-28 pt-24">
        <SectionHeader kicker={tx("Business model")} title={tx("Free for citizens. Paid by those who need scale.")}>{tx("Four revenue streams fund a public-good verification layer.")}</SectionHeader>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {REVENUE().map((r, i) => (
            <motion.div
              key={r.title}
              custom={i}
              variants={reveal}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-60px" }}
              whileHover={{ scale: 1.01 }}
              className="rounded-lg border border-subtle bg-card p-6"
              style={{ borderTop: `2px solid ${r.color}` }}
            >
              <r.icon size={22} style={{ color: r.color }} />
              <div className="mt-4 font-display text-[18px] font-semibold">{r.title}</div>
              <div className="mono mt-1 text-[11.5px]" style={{ color: r.color }}>
                {r.price}
              </div>
              <p className="mb-0 mt-3 text-[14px] leading-relaxed text-secondary">{r.body}</p>
            </motion.div>
          ))}
        </div>

        <div className="mt-10 grid gap-4 md:grid-cols-3">
          {MARKET().map((m, i) => (
            <motion.div
              key={m.tag}
              custom={i}
              variants={reveal}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true }}
              className="glass rounded-lg p-6"
            >
              <div className="mono text-[11px] text-red">{m.tag}</div>
              <p className="mb-0 mt-3 text-[14px] text-secondary">{m.basis}</p>
              <div className="mono mt-4 text-[11px] text-muted">{tx("Estimate, source to be added")}</div>
            </motion.div>
          ))}
        </div>
        <p className="mono mt-4 text-[11px] text-muted">{tx("No market figure is shown until it has a cited source.")}</p>

        <div className="mt-20 flex flex-col items-center gap-5 text-center">
          <h3 className="m-0 font-display text-[28px] font-semibold">{tx("See it work on a real forward.")}</h3>
          <div className="flex flex-wrap justify-center gap-3">
            <Link href="/" className="btn-red">{tx("Verify a claim")}</Link>
            <Link href="/incidents" className="btn-ghost !px-6 !py-3">{tx("Browse incidents")}</Link>
          </div>
        </div>
      </section>
    </>
  );
}
