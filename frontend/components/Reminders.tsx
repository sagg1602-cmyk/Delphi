"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { Bell } from "lucide-react";
import { api } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { DiscoverFeed, Task } from "@/lib/types";
import { getDevUser } from "@/lib/dev-user";
import { isNewSince, readLastSeen } from "@/lib/discover";

const SOON_DAYS = 2;

// Discover for every active interest; the server caches it, so this is cheap after the first call.
const loadDiscover = () => api.getDiscoverFeed();

// Items published since the last Discover visit, newest first.
function newInDiscover(feed: DiscoverFeed | undefined, lastSeen: string | null) {
  if (!feed) return [];
  const seen = new Set<string>();
  return feed.topics
    .flatMap((t) => [...t.sections.news, ...t.sections.watch, ...t.sections.research])
    .filter((item) => !seen.has(item.url) && seen.add(item.url) && isNewSince(item.published_at, lastSeen))
    .sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""));
}

// Days from today (local) to a YYYY-MM-DD due date; negative means overdue.
export function daysUntil(due: string, today: Date = new Date()): number {
  const [y, m, d] = due.split("-").map(Number);
  const dueDay = Date.UTC(y, m - 1, d);
  const todayDay = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((dueDay - todayDay) / 86_400_000);
}

function reminderText(days: number) {
  if (days < 0) return `Overdue by ${-days} day${days === -1 ? "" : "s"}`;
  if (days === 0) return "Due today";
  if (days === 1) return "Due tomorrow";
  return `Due in ${days} days`;
}

// The bell: to-do tasks that are overdue or due within two days. Read-only, in-app.
export default function Reminders() {
  const tasks = useApiData(api.listTasks);
  const discover = useApiData(loadDiscover);
  const [lastSeen] = useState<string | null>(() => (typeof window === "undefined" ? null : readLastSeen(getDevUser())));
  const fresh = newInDiscover(discover.data, lastSeen);
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const rootRef = useRef<HTMLDivElement>(null);

  // Close on outside click or Escape.
  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const due = (tasks.data ?? [])
    .filter((t: Task) => t.status === "todo" && t.due_date)
    .map((t) => ({ task: t, days: daysUntil(t.due_date!) }))
    .filter((r) => r.days <= SOON_DAYS)
    .sort((a, b) => a.days - b.days);
  const count = due.length + fresh.length;
  const labelParts = [due.length && `${due.length} due soon`, fresh.length && `${fresh.length} new in Discover`].filter(Boolean);

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        onClick={() => {
          setOpen((o) => !o);
          if (!open) tasks.reload();
        }}
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={labelParts.length ? `Reminders, ${labelParts.join(", ")}` : "Reminders"}
        className="relative flex h-9 w-9 items-center justify-center rounded-full text-stone-500 hover:bg-stone-100 hover:text-stone-800 focus-visible:outline-2 focus-visible:outline-delphi"
      >
        <Bell className="h-5 w-5" aria-hidden="true" />
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-semibold text-white">
            {count > 9 ? "9+" : count}
          </span>
        )}
      </button>

      {open && (
        <div
          id={panelId}
          className="absolute right-0 top-full z-40 mt-2 w-72 rounded-xl border border-stone-200 bg-white p-3 shadow-lg"
        >
          <p className="text-[11px] font-medium uppercase tracking-wide text-stone-400">Reminders</p>
          {tasks.status === "error" && <p className="mt-2 text-sm text-red-600">{tasks.error.message}</p>}
          {tasks.status !== "error" && due.length === 0 && (
            <p className="mt-2 text-sm text-stone-500">Nothing due in the next {SOON_DAYS} days.</p>
          )}
          {fresh.length > 0 && (
            <div className="mt-3 border-t border-stone-100 pt-3">
              <p className="text-sm font-medium text-stone-900">
                {fresh.length} new in Discover for your interests
              </p>
              <ul className="mt-1 space-y-1">
                {fresh.slice(0, 2).map((item) => (
                  <li key={item.url} className="line-clamp-2 text-xs text-stone-600">
                    {item.title}
                  </li>
                ))}
              </ul>
              <Link
                href="/discover"
                onClick={() => setOpen(false)}
                className="mt-2 inline-block text-sm font-medium text-delphi hover:underline"
              >
                Open Discover
              </Link>
            </div>
          )}
          <ul className="mt-2 space-y-1">
            {due.map(({ task, days }) => (
              <li key={task.id}>
                <Link
                  href={`/tasks?task=${task.id}`}
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-2 py-1.5 hover:bg-stone-50"
                >
                  <p className="text-sm font-medium text-stone-900">{task.title}</p>
                  <p className={`text-xs ${days < 0 ? "text-red-600" : "text-amber-700"}`}>{reminderText(days)}</p>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
