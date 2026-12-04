"use client";

import { useRef, useState, type FormEvent } from "react";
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
  const savingRef = useRef(false); // a ref, so two submits in the same tick can't both pass
  const inputRef = useRef<HTMLInputElement>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Turning an interest on or off. One change at a time, and none while the list is reloading:
  // until the reload lands the rows still show the old state, so a click would compute from stale data.
  const [togglingId, setTogglingId] = useState<number | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const locked = togglingId !== null || interests.status === "loading";

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (savingRef.current) return; // a fast double submit must not create two rows
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError("Give the interest a name.");
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setFormError(null);
    try {
      await api.createInterest({ name: trimmed });
      setName("");
      interests.reload();
      inputRef.current?.focus(); // the button was disabled while saving, so put the cursor back for the next one
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setFormError("You already have that interest.");
      } else {
        setFormError(err instanceof ApiError ? `${err.message} Try again.` : "Couldn't save the interest. Try again.");
      }
    } finally {
      savingRef.current = false;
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
      setRowError(err instanceof ApiError ? err.message : "Couldn't update the interest. Try again.");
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
          Topics you want to explore. Delphi looks for resources that match the ones you&apos;ve switched on.
        </p>
      </header>

      {/* Add an interest */}
      <form onSubmit={handleAdd} className="rounded-2xl border border-stone-200 bg-white p-5">
        <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
          <input
            ref={inputRef}
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              if (formError) setFormError(null); // the message is about the old text
            }}
            readOnly={saving}
            placeholder="Add an interest, e.g. Data science"
            maxLength={100}
            className="rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none focus:border-delphi focus-visible:ring-2 focus-visible:ring-delphi"
            aria-label="Interest name"
            aria-invalid={formError ? true : undefined}
            aria-describedby={formError ? "interest-form-error" : undefined}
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
          <p id="interest-form-error" role="alert" className="mt-3 text-sm text-red-600">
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
                  id={`interest-name-${interest.id}`}
                  className={`min-w-0 flex-1 break-words text-sm font-medium ${
                    interest.active ? "text-stone-900" : "text-stone-400"
                  }`}
                >
                  {interest.name}
                </p>
                <span className="whitespace-nowrap text-xs text-stone-500">{interest.active ? "Active" : "Inactive"}</span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={interest.active}
                  aria-labelledby={`interest-name-${interest.id}`}
                  aria-disabled={locked}
                  onClick={() => handleToggle(interest)}
                  className={`relative h-6 w-11 shrink-0 rounded-full transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-delphi focus-visible:ring-offset-2 aria-disabled:cursor-not-allowed ${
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
