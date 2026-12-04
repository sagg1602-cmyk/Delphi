"use client";

import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import Link from "next/link";
import { PenLine, ImageIcon, Link2, Tag, ArrowRight, LoaderCircle } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { noteFromCapture } from "@/lib/capture";

type SaveState = { kind: "idle" } | { kind: "saving" } | { kind: "saved"; title: string } | { kind: "error"; message: string };

// "Capture a thought": saves what you type as a note (POST /notes).
// Enter saves, Shift+Enter starts a new line.
export default function CaptureCard({ onSaved }: { onSaved?: () => void }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<SaveState>({ kind: "idle" });
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const savedTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const saving = state.kind === "saving";
  const canSave = !saving && noteFromCapture(text) !== null;

  async function save() {
    const note = noteFromCapture(text);
    if (!note || saving) return;
    setState({ kind: "saving" });
    try {
      await api.createNote({ ...note, source_type: "manual" });
      setText("");
      setState({ kind: "saved", title: note.title });
      if (savedTimer.current) clearTimeout(savedTimer.current);
      savedTimer.current = setTimeout(() => setState({ kind: "idle" }), 4000);
      onSaved?.();
    } catch (err) {
      // Keep what they typed so nothing is lost.
      setState({ kind: "error", message: err instanceof ApiError ? err.message : "Couldn't save the note." });
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void save();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void save();
    }
  }

  // Insert a snippet at the cursor (used by the link and tag buttons).
  function insert(snippet: string, selectFrom: number, selectTo: number) {
    const el = textareaRef.current;
    const start = el?.selectionStart ?? text.length;
    const end = el?.selectionEnd ?? text.length;
    const next = text.slice(0, start) + snippet + text.slice(end);
    setText(next);
    if (state.kind === "error") setState({ kind: "idle" });
    requestAnimationFrame(() => {
      if (!el) return;
      el.focus();
      el.setSelectionRange(start + selectFrom, start + selectTo);
    });
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="absolute bottom-6 left-6 z-30 w-72 rounded-2xl border border-stone-200 bg-white p-4 shadow-lg"
      // Keep map dragging from starting when interacting with the card.
      onPointerDown={(e) => e.stopPropagation()}
    >
      <label htmlFor="capture-text" className="flex items-center gap-2 text-sm font-medium text-stone-700">
        <PenLine className="h-4 w-4" aria-hidden="true" />
        Capture a thought…
      </label>
      <textarea
        id="capture-text"
        ref={textareaRef}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          if (state.kind === "error") setState({ kind: "idle" });
        }}
        onKeyDown={handleKeyDown}
        readOnly={saving}
        placeholder="Write a note, idea, or question… (Enter to save)"
        aria-describedby="capture-hint"
        className="mt-3 h-16 w-full resize-none rounded-lg border border-stone-200 p-2 text-xs outline-none focus:border-delphi"
      />
      <p id="capture-hint" className="sr-only">
        Press Enter to save as a note. Shift plus Enter adds a new line.
      </p>

      <div className="mt-2 flex items-center justify-between text-stone-400">
        <div className="flex gap-3">
          <button
            type="button"
            disabled
            title="Images are coming soon"
            aria-label="Attach image (coming soon)"
            className="cursor-not-allowed opacity-50"
          >
            <ImageIcon className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => insert("[link](https://)", 1, 5)}
            title="Insert a link"
            aria-label="Insert a link"
            className="rounded hover:text-stone-600 focus-visible:outline-2 focus-visible:outline-delphi"
          >
            <Link2 className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => insert(" #", 2, 2)}
            title="Add a tag"
            aria-label="Add a tag"
            className="rounded hover:text-stone-600 focus-visible:outline-2 focus-visible:outline-delphi"
          >
            <Tag className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <button
          type="submit"
          disabled={!canSave}
          aria-label="Save to Notes"
          title="Save to Notes (Enter)"
          className="rounded-lg bg-delphi p-1.5 text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-delphi"
        >
          {saving ? (
            <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>

      <div aria-live="polite" className="min-h-0 text-xs">
        {state.kind === "saved" && (
          <p className="mt-2 text-emerald-700">
            Saved “{state.title}” to{" "}
            <Link href="/notes" className="font-medium underline">
              Notes
            </Link>
            .
          </p>
        )}
      </div>
      {state.kind === "error" && (
        <p role="alert" className="mt-2 text-xs text-red-600">
          {state.message}
        </p>
      )}
    </form>
  );
}
