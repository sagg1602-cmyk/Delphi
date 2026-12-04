"use client";

import { Suspense, useEffect, useRef, useState, type FocusEvent, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { Plus } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { Note } from "@/lib/types";
import { ErrorBanner, LoadingRow } from "@/components/StatusMessages";

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

// Handles /notes?note=<id>, the link from the top-bar search. Once the notes have loaded it
// scrolls to that card (id="note-<id>"), focuses it and asks the page to highlight it, or reports
// that the note is gone. It runs once per ?note= value, so reloading the list afterwards (for
// example after deleting another note) does not pull focus back. It is its own component because
// useSearchParams needs a Suspense boundary in a prerendered page.
function DeepLinkFocus({
  notes,
  setHighlightId,
  setMissing,
}: {
  notes: Note[] | undefined;
  setHighlightId: (id: number | null) => void;
  setMissing: (missing: boolean) => void;
}) {
  const wanted = useSearchParams().get("note");
  const handled = useRef<string | null>(null);

  useEffect(() => {
    // The link is gone (for example the sidebar "My Notes" link): drop the old notice and
    // forget the handled id, so the same ?note= value works again next time.
    if (!wanted) {
      handled.current = null;
      setMissing(false);
      return;
    }
    // Wait for the list. If loading failed, the page already shows an error banner.
    if (!notes || handled.current === wanted) return;
    handled.current = wanted;

    const note = notes.find((n) => String(n.id) === wanted);
    const card = note ? document.getElementById(`note-${note.id}`) : null;
    if (!note || !card) {
      setHighlightId(null);
      setMissing(true);
      return;
    }
    setMissing(false);
    card.scrollIntoView({ block: "center" });
    card.focus({ preventScroll: true });
    setHighlightId(note.id);
  }, [wanted, notes, setHighlightId, setMissing]);

  return null;
}

export default function NotesPage() {
  const notes = useApiData(api.listNotes);

  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Deep link from the top-bar search (?note=<id>)
  const [highlightId, setHighlightId] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);

  // Deleting a note: "Delete" asks first, then "Confirm delete" sends the request.
  const [confirmingId, setConfirmingId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<{ id: number; message: string } | null>(null);
  // Notes the server has confirmed deleted. The list reload keeps showing stale data until it lands,
  // so without this a deleted card would flash back as an idle "Delete" button.
  const [removedIds, setRemovedIds] = useState<Set<number>>(new Set());
  const focusDeleteButtonOf = useRef<number | null>(null);

  // The highlight fades after a few seconds (it also clears when focus leaves the card)
  useEffect(() => {
    if (highlightId === null) return;
    const timer = setTimeout(() => setHighlightId(null), 3000);
    return () => clearTimeout(timer);
  }, [highlightId]);

  // After "Cancel", give keyboard focus back to the card's Delete button (it was replaced while asking)
  useEffect(() => {
    if (confirmingId === null && focusDeleteButtonOf.current !== null) {
      document.getElementById(`delete-note-${focusDeleteButtonOf.current}`)?.focus();
      focusDeleteButtonOf.current = null;
    }
  }, [confirmingId]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) {
      setFormError("Give the note a title.");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await api.createNote({ title: title.trim(), content });
      setTitle("");
      setContent("");
      notes.reload();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Couldn't save the note.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(note: Note) {
    if (deletingId !== null) return;
    setDeletingId(note.id);
    setDeleteError(null);
    try {
      await api.deleteNote(note.id); // DELETE /notes/{id} answers 204 with no body
      setRemovedIds((ids) => new Set(ids).add(note.id));
      setConfirmingId(null);
      notes.reload();
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        // Already gone on the server (deleted somewhere else): the card just goes away, and the list refreshes
        setRemovedIds((ids) => new Set(ids).add(note.id));
        setConfirmingId(null);
        notes.reload();
      } else {
        // The note stays on screen and the reason is shown on its card, so a failure never looks like a delete.
        setDeleteError({
          id: note.id,
          message: err instanceof ApiError ? err.message : "Couldn't delete the note. Try again.",
        });
      }
    } finally {
      setDeletingId(null);
    }
  }

  // Ring on the card a search result pointed at. The offset keeps it clear of the text without moving the layout.
  const highlightClass = (id: number) =>
    highlightId === id ? "ring-2 ring-delphi ring-offset-4 ring-offset-white" : "";
  const clearHighlightOnBlur = (id: number) => (event: FocusEvent<HTMLElement>) => {
    if (highlightId === id && !event.currentTarget.contains(event.relatedTarget)) setHighlightId(null);
  };

  const visibleNotes = notes.data?.filter((n) => !removedIds.has(n.id));

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Suspense fallback={null}>
        <DeepLinkFocus notes={notes.data} setHighlightId={setHighlightId} setMissing={setMissing} />
      </Suspense>

      <header>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">My Notes</h1>
        <p className="mt-1 text-stone-500">Everything you&apos;ve captured. Delphi connects notes to your tasks.</p>
      </header>

      {/* Always mounted so screen readers announce the text when it appears; sr-only (no layout space) while empty */}
      <p role="status" className={missing ? "text-sm text-stone-600" : "sr-only"}>
        {missing ? "That note isn't in your list anymore." : ""}
      </p>

      {/* Create a note */}
      <form onSubmit={handleCreate} className="space-y-3 rounded-2xl border border-stone-200 bg-white p-5">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Title, e.g. Calculus: derivative rules"
          maxLength={200}
          className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm font-medium outline-none focus:border-delphi"
          aria-label="Note title"
        />
        <textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Write your note…"
          rows={4}
          className="w-full resize-y rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none focus:border-delphi"
          aria-label="Note content"
        />
        <div className="flex items-center justify-between">
          <p className="text-sm text-red-600">{formError}</p>
          <button
            type="submit"
            disabled={saving}
            className="flex items-center gap-1.5 rounded-lg bg-delphi px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            {saving ? "Saving…" : "Save note"}
          </button>
        </div>
      </form>

      {/* Note list */}
      {notes.status === "loading" && !notes.data && <LoadingRow label="Loading notes…" />}
      {notes.status === "error" && <ErrorBanner message={notes.error.message} onRetry={notes.reload} />}

      {visibleNotes && visibleNotes.length === 0 && (
        <p className="text-sm text-stone-500">No notes yet. Your first one goes above.</p>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {visibleNotes?.map((note) => {
          const confirming = confirmingId === note.id;
          const deleting = deletingId === note.id;
          return (
            <article
              key={note.id}
              id={`note-${note.id}`}
              tabIndex={-1}
              onBlur={clearHighlightOnBlur(note.id)}
              className={`rounded-2xl border border-stone-200 bg-white p-5 outline-hidden ${highlightClass(note.id)}`}
            >
              <h2 className="font-semibold text-stone-900">{note.title}</h2>
              {note.content && (
                <p className="mt-2 line-clamp-4 whitespace-pre-line text-sm text-stone-600">{note.content}</p>
              )}
              <div className="mt-3 flex items-center justify-between gap-2">
                <p className="text-xs text-stone-400">{formatDate(note.created_at)}</p>
                {confirming ? (
                  // Cancel sits where Delete was, so a fast double-click on Delete can never confirm it.
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleDelete(note)}
                      aria-disabled={deletingId !== null}
                      aria-label={`${deleting ? "Deleting" : "Confirm delete"} note: ${note.title}`}
                      className="whitespace-nowrap rounded-lg bg-red-600 px-3 py-1 text-xs font-medium text-white hover:bg-red-700 aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                    >
                      {deleting ? "Deleting…" : "Confirm delete"}
                    </button>
                    <button
                      type="button"
                      autoFocus
                      onClick={() => {
                        focusDeleteButtonOf.current = note.id;
                        setConfirmingId(null);
                        setDeleteError(null);
                      }}
                      disabled={deleting}
                      aria-label={`Cancel deleting note: ${note.title}`}
                      className="whitespace-nowrap rounded-lg border border-stone-200 px-3 py-1 text-xs font-medium text-stone-600 hover:bg-stone-50 disabled:opacity-50"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    id={`delete-note-${note.id}`}
                    onClick={() => {
                      setConfirmingId(note.id);
                      setDeleteError(null);
                    }}
                    disabled={deletingId !== null}
                    aria-label={`Delete note: ${note.title}`}
                    className="whitespace-nowrap rounded-lg px-2 py-1 text-xs font-medium text-stone-500 hover:bg-stone-100 hover:text-red-700 disabled:opacity-50"
                  >
                    Delete
                  </button>
                )}
              </div>
              {deleteError?.id === note.id && (
                <p role="alert" className="mt-2 text-xs text-red-600">
                  {deleteError.message}
                </p>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
