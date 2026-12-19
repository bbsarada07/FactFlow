import { useCallback, useEffect, useState } from "react";
import Head from "next/head";
import Link from "next/link";
import { CalendarPlus, CheckCircle2, Circle, Download, ListTodo, RotateCw, Trash2 } from "lucide-react";
import toast from "react-hot-toast";

import ShieldNav from "@/components/shield/ShieldNav";
import SignInAgain from "@/components/SignInAgain";
import { API_URL, deleteItem, listItems, setItemStatus } from "@/lib/api";
import { useT, tx } from "@/lib/i18n";

function when(item) {
  if (item.starts_at) {
    return new Date(item.starts_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  }
  return item.when_text || "";
}

/** Tasks and calendar events your agent proposed from emails and you approved. Nothing here was added without you. */
export default function TasksPage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const t = useT();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setItems((await listItems()).items || []);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggle = async (item) => {
    setBusy(item.id);
    try {
      const updated = await setItemStatus(item.id, item.status === "done" ? "open" : "done");
      setItems((list) => list.map((x) => (x.id === item.id ? updated : x)));
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (item) => {
    setBusy(item.id);
    try {
      await deleteItem(item.id);
      setItems((list) => list.filter((x) => x.id !== item.id));
      toast.success(t("tasks.removed"));
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(null);
    }
  };

  const tasks = items.filter((x) => x.kind === "task");
  const events = items.filter((x) => x.kind === "event");

  return (
    <>
      <Head>
        <title>Tasks and events · FactFlow</title>
      </Head>
      <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <ShieldNav />
        <div className="mb-5">
          <h1 className="font-display text-[22px] font-bold text-primary">{t("tasks.title")}</h1>
          <p className="mt-1 max-w-2xl text-[13.5px] text-secondary">
            {t("tasks.intro")}{" "}
            <Link href="/shield/approvals" className="text-red underline-offset-2 hover:underline">
              {t("shield.needsYou")}
            </Link>
            .
          </p>
        </div>

        {loading && <p className="text-secondary" aria-busy="true">{t("common.loading")}</p>}

        {!loading && error && (
          <div className="rounded-lg border border-subtle bg-card p-6 text-center" role="alert">
            <p className="text-[13.5px] text-secondary">{error.message}</p>
            <div className="mt-3 flex justify-center">
              {error.status === 401 ? (
                <SignInAgain />
              ) : (
                <button type="button" onClick={load} className="btn-red !px-4 !py-2 !text-[13px]">
                  <RotateCw size={14} /> {t("common.tryAgain")}
                </button>
              )}
            </div>
          </div>
        )}

        {!loading && !error && items.length === 0 && (
          <div className="rounded-lg border border-subtle bg-card p-8 text-center">
            <ListTodo size={30} className="mx-auto mb-2 text-muted" aria-hidden="true" />
            <p className="text-[13.5px] text-secondary">
              {t("tasks.empty")}
            </p>
          </div>
        )}

        {!loading && !error && items.length > 0 && (
          <div className="grid gap-6 md:grid-cols-2">
            <section aria-labelledby="tasks-h">
              <h2 id="tasks-h" className="mb-2 flex items-center gap-2 text-[14px] font-semibold text-primary">
                <ListTodo size={16} className="text-red" aria-hidden="true" /> {t("tasks.tasks")} ({tasks.length})
              </h2>
              <ul className="flex flex-col gap-2">
                {tasks.map((task) => (
                  <li key={task.id} className="flex items-start gap-3 rounded-md border border-subtle bg-card p-3">
                    <button
                      type="button"
                      onClick={() => toggle(task)}
                      disabled={busy === task.id}
                      aria-pressed={task.status === "done"}
                      aria-label={task.status === "done" ? `Mark "${task.title}" as not done` : `Mark "${task.title}" as done`}
                      className="mt-0.5 text-secondary hover:text-primary"
                    >
                      {task.status === "done" ? <CheckCircle2 size={18} className="text-green" /> : <Circle size={18} />}
                    </button>
                    <div className="min-w-0 flex-1">
                      <p className={`break-words text-[13.5px] ${task.status === "done" ? "text-muted line-through" : "text-primary"}`}>
                        {task.title}
                      </p>
                      <p className="mt-0.5 text-[12px] text-muted">
                        {when(task)}
                        {task.email_link && (
                          <>
                            {when(task) ? " · " : ""}
                            <a href={task.email_link} className="hover:text-primary hover:underline">
                              {t("tasks.fromEmail")}
                            </a>
                          </>
                        )}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => remove(task)}
                      disabled={busy === task.id}
                      aria-label={`Remove "${task.title}"`}
                      className="text-muted hover:text-red"
                    >
                      <Trash2 size={15} />
                    </button>
                  </li>
                ))}
                {tasks.length === 0 && <li className="text-[13px] text-muted">{t("tasks.noTasks")}</li>}
              </ul>
            </section>

            <section aria-labelledby="events-h">
              <h2 id="events-h" className="mb-2 flex items-center gap-2 text-[14px] font-semibold text-primary">
                <CalendarPlus size={16} className="text-red" aria-hidden="true" /> {t("tasks.events")} ({events.length})
              </h2>
              <ul className="flex flex-col gap-2">
                {events.map((e) => (
                  <li key={e.id} className="rounded-md border border-subtle bg-card p-3">
                    <div className="flex items-start gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="break-words text-[13.5px] text-primary">{e.title}</p>
                        <p className="mt-0.5 text-[12px] text-muted">
                          {[when(e), e.location].filter(Boolean).join(" · ") || t("tasks.noTime")}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => remove(e)}
                        disabled={busy === e.id}
                        aria-label={`Remove "${e.title}"`}
                        className="text-muted hover:text-red"
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <a
                        href={e.google_calendar_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn-ghost !px-3 !py-1.5 !text-[12px]"
                      >
                        <CalendarPlus size={13} /> {t("tasks.addGoogle")}
                      </a>
                      {e.ics_url && (
                        <a href={`${API_URL}${e.ics_url}`} className="btn-ghost !px-3 !py-1.5 !text-[12px]">
                          <Download size={13} />{" "}{tx(".ics file")}</a>
                      )}
                    </div>
                  </li>
                ))}
                {events.length === 0 && <li className="text-[13px] text-muted">{t("tasks.noEvents")}</li>}
              </ul>
            </section>
          </div>
        )}
      </div>
    </>
  );
}
