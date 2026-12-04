"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Plus } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import type { Note } from "@/lib/types";
import { ErrorBanner, LoadingRow } from "@/components/StatusMessages";

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export default function NotesPage() {
  const notes = useApiData(api.listNotes);

  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Deleting a note: "Delete" asks first, then "Confirm delete" sends the request.
  const [confirmingId, setConfirmingId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<{ id: number; message: string } | null>(null);
  const focusDeleteButtonOf = useRef<number | null>(null);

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
      setConfirmingId(null);
      notes.reload();
    } catch (err) {
      // The note stays on screen and the reason is shown on its card, so a failure never looks like a delete.
      setDeleteError({
        id: note.id,
        message: err instanceof ApiError ? err.message : "Couldn't delete the note.",
      });
      if (err instanceof ApiError && err.status === 404) {
        // Already gone on the server: refresh so the list tells the truth
        setConfirmingId(null);
        notes.reload();
      }
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">My Notes</h1>
        <p className="mt-1 text-stone-500">Everything you&apos;ve captured. Delphi connects notes to your tasks.</p>
      </header>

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

      {notes.data && notes.data.length === 0 && (
        <p className="text-sm text-stone-500">No notes yet. Your first one goes above.</p>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {notes.data?.map((note) => {
          const confirming = confirmingId === note.id;
          const deleting = deletingId === note.id;
          return (
            <article key={note.id} className="rounded-2xl border border-stone-200 bg-white p-5">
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
                      disabled={deletingId !== null}
                      aria-label={`Confirm delete note: ${note.title}`}
                      className="rounded-lg bg-red-600 px-3 py-1 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50"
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
                      className="rounded-lg border border-stone-200 px-3 py-1 text-xs font-medium text-stone-600 hover:bg-stone-50 disabled:opacity-50"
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
                    className="rounded-lg px-2 py-1 text-xs font-medium text-stone-500 hover:bg-stone-100 hover:text-red-700 disabled:opacity-50"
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
