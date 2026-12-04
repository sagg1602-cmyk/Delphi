"use client";

import { Suspense, useEffect, useRef, useState, type FocusEvent, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { Plus, Clock, CalendarDays } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { Task } from "@/lib/types";
import { ErrorBanner, LoadingRow } from "@/components/StatusMessages";

// "2026-10-30" → a local date. (new Date("2026-10-30") would read it as UTC
// and show the day before in California.)
function parseDay(day: string) {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function dueLabel(due: string | null) {
  if (!due) return null;
  const date = parseDay(due);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((date.getTime() - today.getTime()) / 86_400_000);
  const text = date.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  if (days < 0) return { text: `Overdue · ${text}`, tone: "text-red-600" };
  if (days === 0) return { text: "Due today", tone: "text-amber-700" };
  return { text: `Due ${text}`, tone: "text-stone-500" };
}

// Undated tasks go last; otherwise earliest due date first
function byDueDate(a: Task, b: Task) {
  if (!a.due_date) return 1;
  if (!b.due_date) return -1;
  return a.due_date.localeCompare(b.due_date);
}

// Handles /tasks?task=<id>, the link on a Today card. Once the tasks have loaded it scrolls to
// that row (id="task-<id>"), focuses it and asks the page to highlight it, or reports that the
// task is gone. It runs once per ?task= value, so reloading the list afterwards (for example
// after completing a task) does not pull focus back. It is its own component because
// useSearchParams needs a Suspense boundary in a prerendered page.
function DeepLinkFocus({
  tasks,
  setHighlightId,
  setMissing,
}: {
  tasks: Task[] | undefined;
  setHighlightId: (id: number | null) => void;
  setMissing: (missing: boolean) => void;
}) {
  const wanted = useSearchParams().get("task");
  const handled = useRef<string | null>(null);

  useEffect(() => {
    // The link is gone (for example the sidebar "Tasks" link): drop the old notice and
    // forget the handled id, so the same ?task= value works again next time.
    if (!wanted) {
      handled.current = null;
      setMissing(false);
      return;
    }
    // Wait for the list. If loading failed, the page already shows an error banner.
    if (!tasks || handled.current === wanted) return;
    handled.current = wanted;

    const task = tasks.find((t) => String(t.id) === wanted);
    const row = task ? document.getElementById(`task-${task.id}`) : null;
    if (!task || !row) {
      setHighlightId(null);
      setMissing(true);
      return;
    }
    setMissing(false);
    row.scrollIntoView({ block: "center" });
    row.focus({ preventScroll: true });
    setHighlightId(task.id);
  }, [wanted, tasks, setHighlightId, setMissing]);

  return null;
}

export default function TasksPage() {
  const tasks = useApiData(api.listTasks);

  // Deep link from a Today card (?task=<id>)
  const [highlightId, setHighlightId] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);

  // The highlight fades after a few seconds (it also clears when focus leaves the row)
  useEffect(() => {
    if (highlightId === null) return;
    const timer = setTimeout(() => setHighlightId(null), 3000);
    return () => clearTimeout(timer);
  }, [highlightId]);

  // Form fields
  const [title, setTitle] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [duration, setDuration] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Marking complete
  const [completingId, setCompletingId] = useState<number | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  async function handleAdd(event: FormEvent) {
    event.preventDefault(); // stop the browser from reloading the page
    if (!title.trim()) {
      setFormError("Give the task a title.");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await api.createTask({
        title: title.trim(),
        due_date: dueDate || null,
        // Only send a duration if one was typed
        ...(duration ? { duration_minutes: Number(duration) } : {}),
      });
      setTitle("");
      setDueDate("");
      setDuration("");
      tasks.reload();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Couldn't save the task.");
    } finally {
      setSaving(false);
    }
  }

  async function handleComplete(task: Task) {
    setCompletingId(task.id);
    setRowError(null);
    try {
      await api.completeTask(task.id); // PATCH /tasks/{id} { status: "done" }
      tasks.reload();
    } catch (err) {
      setRowError(err instanceof ApiError ? err.message : "Couldn't update the task.");
    } finally {
      setCompletingId(null);
    }
  }

  const all = tasks.data ?? [];
  const todo = all.filter((t) => t.status !== "done").sort(byDueDate);
  const done = all.filter((t) => t.status === "done");

  // Ring on the row a Today card pointed at. The offset keeps it clear of the text without moving the layout.
  const highlightClass = (id: number) =>
    highlightId === id ? "rounded-lg ring-2 ring-delphi ring-offset-4 ring-offset-white" : "";
  const clearHighlightOnBlur = (id: number) => (event: FocusEvent<HTMLLIElement>) => {
    if (highlightId === id && !event.currentTarget.contains(event.relatedTarget)) setHighlightId(null);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Suspense fallback={null}>
        <DeepLinkFocus tasks={tasks.data} setHighlightId={setHighlightId} setMissing={setMissing} />
      </Suspense>

      <header>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">Tasks</h1>
        <p className="mt-1 text-stone-500">What&apos;s on your plate. Delphi uses due dates to plan your Today.</p>
      </header>

      {/* Always mounted so screen readers announce the text when it appears; sr-only (no layout space) while empty */}
      <p role="status" className={missing ? "text-sm text-stone-600" : "sr-only"}>
        {missing ? "That task isn't in your list anymore." : ""}
      </p>

      {/* Add a task */}
      <form onSubmit={handleAdd} className="rounded-2xl border border-stone-200 bg-white p-5">
        <div className="grid gap-3 sm:grid-cols-[1fr_160px_130px_auto]">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Add a task, e.g. Calculus problem set"
            maxLength={200}
            className="rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none focus:border-delphi"
            aria-label="Task title"
          />
          <input
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className="rounded-lg border border-stone-200 px-3 py-2 text-sm text-stone-600 outline-none focus:border-delphi"
            aria-label="Due date"
          />
          <input
            type="number"
            min={1}
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
            placeholder="Minutes"
            className="rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none focus:border-delphi"
            aria-label="Duration in minutes"
          />
          <button
            type="submit"
            disabled={saving}
            className="flex items-center justify-center gap-1.5 rounded-lg bg-delphi px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            {saving ? "Adding…" : "Add"}
          </button>
        </div>
        {formError && <p className="mt-3 text-sm text-red-600">{formError}</p>}
      </form>

      {rowError && <ErrorBanner message={rowError} />}

      {/* Task list */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">To do</h2>
          {tasks.status === "loading" && tasks.data && <span className="text-xs text-stone-400">Refreshing…</span>}
        </div>

        {tasks.status === "loading" && !tasks.data && <LoadingRow label="Loading tasks…" />}
        {tasks.status === "error" && (
          <div className="mt-3">
            <ErrorBanner message={tasks.error.message} onRetry={tasks.reload} />
          </div>
        )}

        {tasks.data && todo.length === 0 && (
          <p className="py-6 text-sm text-stone-500">Nothing to do. Add a task above to get study suggestions.</p>
        )}

        <ul className="mt-2 divide-y divide-stone-100">
          {todo.map((task) => {
            const due = dueLabel(task.due_date);
            const busy = completingId === task.id;
            return (
              <li
                key={task.id}
                id={`task-${task.id}`}
                tabIndex={-1}
                onBlur={clearHighlightOnBlur(task.id)}
                className={`flex items-center gap-3 py-3 outline-hidden ${busy ? "opacity-50" : ""} ${highlightClass(task.id)}`}
              >
                <input
                  type="checkbox"
                  checked={busy}
                  disabled={busy}
                  onChange={() => handleComplete(task)}
                  className="h-4 w-4 cursor-pointer accent-delphi"
                  aria-label={`Mark "${task.title}" complete`}
                />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-stone-900">{task.title}</p>
                  <div className="mt-0.5 flex gap-4 text-xs">
                    {due && (
                      <span className={`flex items-center gap-1 ${due.tone}`}>
                        <CalendarDays className="h-3.5 w-3.5" /> {due.text}
                      </span>
                    )}
                    {task.duration_minutes ? (
                      <span className="flex items-center gap-1 text-stone-500">
                        <Clock className="h-3.5 w-3.5" /> {task.duration_minutes} min
                      </span>
                    ) : null}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {done.length > 0 && (
        <section className="rounded-2xl border border-stone-200 bg-white p-5">
          <h2 className="font-semibold text-stone-500">Done ({done.length})</h2>
          <ul className="mt-2 space-y-2">
            {done.map((task) => (
              <li
                key={task.id}
                id={`task-${task.id}`}
                tabIndex={-1}
                onBlur={clearHighlightOnBlur(task.id)}
                className={`text-sm text-stone-400 line-through outline-hidden ${highlightClass(task.id)}`}
              >
                {task.title}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
