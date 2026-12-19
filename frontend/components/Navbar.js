import { Check, Loader2, LogIn, LogOut, Settings, UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/router";
import { useEffect, useRef, useState } from "react";

import Logo from "@/components/Logo";
import { getNeedsYou } from "@/lib/api";
import { listAccounts, signInUrl, signOut, switchAccount, useAuth, useSignIn } from "@/lib/auth";
import { LanguageSwitch, useT } from "@/lib/i18n";

const LINKS = [
  { href: "/", label: "nav.check" },
  { href: "/shield", label: "nav.mail", match: (p) => (p.startsWith("/shield") && p !== "/shield/approvals") || p === "/compose" },
  { href: "/shield/approvals", label: "nav.needsYou", badge: true },
  { href: "/tracker", label: "nav.tracker" },
  { href: "/incidents", label: "nav.incidents" },
  { href: "/about", label: "nav.about" },
];

/** How many things wait for the signed-in user (approvals + alerts), refreshed every minute. */
function useNeedsYouCount() {
  const { status } = useAuth();
  const { asPath } = useRouter();
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (status !== "signed_in") return undefined;
    let alive = true;
    const load = () => getNeedsYou().then((r) => alive && setCount(r.total || 0)).catch(() => {});
    load();
    const id = setInterval(load, 60000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [status, asPath]);
  return status === "signed_in" ? count : 0;
}

export default function Navbar() {
  const { pathname } = useRouter();
  const needsYou = useNeedsYouCount();
  const t = useT();

  return (
    <header
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-between gap-2 px-3 sm:px-6"
      style={{
        height: "var(--nav-height)",
        background: "rgba(250,250,250,0.8)",
        backdropFilter: "saturate(1.6) blur(16px)",
        WebkitBackdropFilter: "saturate(1.6) blur(16px)",
        borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      <Link href="/" className="flex shrink-0 items-center gap-2" aria-label="FactFlow home">
        <Logo size={26} />
        <span className="hidden text-[16px] font-semibold sm:inline">FactFlow</span>
      </Link>

      <nav className="flex items-center gap-0.5 overflow-x-auto rounded-full border border-subtle bg-card/80 p-1 no-scrollbar nav-fade pr-8 md:pr-1">
        {LINKS.map((l) => {
          const active = l.match ? l.match(pathname) : l.href === "/" ? pathname === "/" : pathname.startsWith(l.href);
          return (
            <Link
              key={l.href}
              href={l.href}
              className={`relative flex shrink-0 items-center rounded-full px-3 py-1.5 text-[12.5px] sm:text-[13.5px] font-medium transition-colors duration-200 ${
                active ? "bg-primary text-white" : "text-secondary hover:bg-hover hover:text-primary"
              }`}
            >
              {t(l.label)}
              {l.badge && needsYou > 0 && (
                <span
                  className="mono ml-1.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 text-[10px] font-bold text-white"
                  style={{ background: "#e11d2e" }}
                  aria-label={t("nav.waiting", { n: needsYou })}
                >
                  {needsYou > 99 ? "99+" : needsYou}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="flex shrink-0 items-center gap-2">
        <LanguageSwitch />
        <AccountMenu />
      </div>
    </header>
  );
}

function initials(user) {
  const base = (user?.name || user?.email || "?").trim();
  return base
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");
}

/** Sign in, or the signed-in person's menu (settings, sign out). */
function Avatar({ person, size = 28 }) {
  if (person?.picture_url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={person.picture_url} alt="" referrerPolicy="no-referrer" className="shrink-0 rounded-full" style={{ width: size, height: size }} />;
  }
  return (
    <span className="flex shrink-0 items-center justify-center rounded-full text-[11px] font-semibold text-primary" style={{ width: size, height: size, background: "rgba(225,29,46,0.12)" }}>
      {initials(person)}
    </span>
  );
}

/** Sign in, or the account menu: every account signed in on this browser (switch with one click), add another,
 * settings and sign out. Like Google's account switcher: switching never signs anything out. */
function AccountMenu() {
  const { status, user } = useAuth();
  const { asPath, pathname } = useRouter();
  const [open, setOpen] = useState(false);
  const [accounts, setAccounts] = useState(null);
  const [busy, setBusy] = useState(null);
  const [problem, setProblem] = useState("");
  const box = useRef(null);
  const signIn = useSignIn(asPath);
  const t = useT();

  useEffect(() => {
    if (!open) return undefined;
    setProblem("");
    listAccounts().then((r) => setAccounts(r.accounts)).catch(() => setAccounts(null));
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    const esc = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  if (status === "loading") return <div className="h-8 w-8 shrink-0" />;
  if (status !== "signed_in") {
    if (pathname === "/login") return <div className="w-8 shrink-0" />;
    return (
      <a href={signInUrl(asPath)} onClick={signIn.go} className="btn-red shrink-0 !py-1.5 !px-3 !text-[12px]">
        <LogIn size={13} /> {signIn.phase === "waking" ? t("nav.waking") : t("nav.signIn")}
      </a>
    );
  }

  const others = (accounts || []).filter((a) => !a.active);
  const full = accounts && accounts.length >= 5;
  const go = async (id) => {
    setBusy(id);
    try {
      await switchAccount(id);
    } catch (err) {
      setProblem(err.message);
      setBusy(null);
    }
  };

  return (
    <div className="relative shrink-0" ref={box}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 rounded-full border border-subtle bg-card py-0.5 pl-0.5 pr-2 transition-colors hover:border-active"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={t("nav.account")}
      >
        <Avatar person={user} />
        <span className="hidden max-w-[140px] truncate text-[12.5px] text-secondary lg:inline">{user?.name || user?.email}</span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-11 w-72 overflow-hidden rounded-xl border border-subtle bg-card shadow-[0_24px_60px_-24px_rgba(9,9,11,0.35)]">
          <div className="flex items-center gap-3 border-b border-subtle px-4 py-3.5">
            <Avatar person={user} size={36} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-[14px] font-semibold text-primary">{user?.name || t("acct.yours")}</div>
              <div className="truncate text-[12.5px] text-secondary">{user?.email}</div>
            </div>
            <Check size={16} className="shrink-0 text-green" aria-label={t("acct.active")} />
          </div>
          {others.length > 0 && (
            <div className="border-b border-subtle py-1.5">
              <p className="px-4 pb-1 pt-1.5 text-[12px] font-medium text-muted">{t("acct.switch")}</p>
              {others.map((a) => (
                <button key={a.id} type="button" role="menuitem" disabled={Boolean(busy)} onClick={() => go(a.id)} className="flex w-full items-center gap-3 px-4 py-2 text-left hover:bg-hover disabled:opacity-60">
                  <Avatar person={a} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13.5px] font-medium text-primary">{a.name || a.email}</span>
                    <span className="block truncate text-[12px] text-secondary">{a.email}</span>
                  </span>
                  {busy === a.id && <Loader2 size={14} className="animate-spin text-muted" />}
                </button>
              ))}
            </div>
          )}
          {problem && <p role="alert" className="px-4 pt-2 text-[12.5px] text-red">{problem}</p>}
          {full ? (
            <p className="px-4 py-2.5 text-[12.5px] text-muted">{t("acct.full")}</p>
          ) : (
            <Link href={`/login?add=1&next=${encodeURIComponent(asPath)}`} role="menuitem" onClick={() => setOpen(false)} className="flex items-center gap-2 px-4 py-2.5 text-[13px] text-primary hover:bg-hover">
              <UserPlus size={14} /> {t("acct.add")}
            </Link>
          )}
          <Link href="/settings" role="menuitem" onClick={() => setOpen(false)} className="flex items-center gap-2 px-4 py-2.5 text-[13px] text-secondary hover:bg-hover hover:text-primary">
            <Settings size={14} /> {t("nav.settings")}
          </Link>
          <button type="button" role="menuitem" onClick={signOut} className="flex w-full items-center gap-2 border-t border-subtle px-4 py-2.5 text-left text-[13px] text-secondary hover:bg-hover hover:text-primary">
            <LogOut size={14} /> {others.length ? t("acct.signOutThis") : t("nav.signOut")}
          </button>
        </div>
      )}
    </div>
  );
}
