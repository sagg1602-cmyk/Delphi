"use client";

import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { Interest } from "@/lib/types";
import { ErrorBanner, LoadingRow } from "@/components/StatusMessages";

export default function InterestsPage() {
  const interests = useApiData(api.listInterests);

  // Add form
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Turning an interest on or off. One change at a time, and none while the list is reloading:
  // until the reload lands the rows still show the old state, so a click would compute from stale data.
  const [togglingId, setTogglingId] = useState<number | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const locked = togglingId !== null || interests.status === "loading";

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (saving) return; // a fast double submit must not create two rows
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError("Give the interest a name.");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await api.createInterest({ name: trimmed });
      setName("");
      interests.reload();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setFormError("You already have that interest.");
      } else {
        setFormError(err instanceof ApiError ? err.message : "Couldn't save the interest.");
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleToggle(interest: Interest) {
    if (locked) return;
    setTogglingId(interest.id);
    setRowError(null);
    try {
      // PATCH /interests/{id} { active }. The switch only moves once the list reloads,
      // so a failed save never looks like it worked.
      await api.updateInterest(interest.id, { active: !interest.active });
      interests.reload();
    } catch (err) {
      setRowError(err instanceof ApiError ? err.message : "Couldn't update the interest.");
      interests.reload(); // after a dropped connection the server may have applied it: show what is saved
    } finally {
      setTogglingId(null);
    }
  }

  const list = interests.data ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">Interests</h1>
        <p className="mt-1 text-stone-500">
          Topics you want to explore. Delphi looks for resources that match the ones that are on.
        </p>
      </header>

      {/* Add an interest */}
      <form onSubmit={handleAdd} className="rounded-2xl border border-stone-200 bg-white p-5">
        <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Add an interest, e.g. Data science"
            maxLength={100}
            className="rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none focus:border-delphi focus-visible:ring-2 focus-visible:ring-delphi/40"
            aria-label="Interest name"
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
        {formError && (
          <p role="alert" className="mt-3 text-sm text-red-600">
            {formError}
          </p>
        )}
      </form>

      {rowError && <ErrorBanner message={rowError} />}

      {/* Interest list */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Your interests</h2>
          {interests.status === "loading" && interests.data && (
            <span className="text-xs text-stone-400">Refreshing…</span>
          )}
        </div>

        {interests.status === "loading" && !interests.data && <LoadingRow label="Loading interests…" />}
        {interests.status === "error" && (
          <div className="mt-3">
            <ErrorBanner message={interests.error.message} onRetry={interests.reload} />
          </div>
        )}

        {interests.data && list.length === 0 && (
          <p className="py-6 text-sm text-stone-500">
            No interests yet. Add one above and Delphi will look for resources that match it.
          </p>
        )}

        <ul className="mt-2 divide-y divide-stone-100">
          {list.map((interest) => {
            const busy = togglingId === interest.id;
            return (
              <li key={interest.id} className={`flex items-center gap-3 py-3 ${busy ? "opacity-50" : ""}`}>
                {/* A switched-off interest greys out, so you can see what Delphi is ignoring */}
                <p
                  className={`min-w-0 flex-1 break-words text-sm font-medium ${
                    interest.active ? "text-stone-900" : "text-stone-400"
                  }`}
                >
                  {interest.name}
                </p>
                <span className="text-xs text-stone-500">{interest.active ? "Active" : "Inactive"}</span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={interest.active}
                  aria-label={`${interest.name} active`}
                  aria-disabled={locked}
                  onClick={() => handleToggle(interest)}
                  className={`relative h-6 w-11 shrink-0 rounded-full transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-delphi/40 focus-visible:ring-offset-2 aria-disabled:cursor-not-allowed ${
                    interest.active ? "bg-delphi" : "bg-stone-300"
                  }`}
                >
                  <span
                    className={`absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white transition-transform ${
                      interest.active ? "translate-x-5" : ""
                    }`}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
