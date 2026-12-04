"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { Bell } from "lucide-react";
import { api } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { Task } from "@/lib/types";

const SOON_DAYS = 2;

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
        aria-label={due.length ? `Reminders, ${due.length} due soon` : "Reminders"}
        className="relative flex h-9 w-9 items-center justify-center rounded-full text-stone-500 hover:bg-stone-100 hover:text-stone-800 focus-visible:outline-2 focus-visible:outline-delphi"
      >
        <Bell className="h-5 w-5" aria-hidden="true" />
        {due.length > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-semibold text-white">
            {due.length}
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
