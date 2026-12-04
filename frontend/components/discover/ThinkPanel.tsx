"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, LoaderCircle } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import type { DiscoverItem } from "@/lib/types";

type SaveState = { kind: "idle" } | { kind: "saving" } | { kind: "saved"; noteId: number } | { kind: "error"; message: string };

// The nudge: one question at a time, in large type, with the real item it quotes.
// Answering it saves the thinking as a note, so an idea doesn't evaporate.
export default function ThinkPanel({
  label, prompts, quotable,
}: { label: string; prompts: string[]; quotable: DiscoverItem[] }) {
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  if (prompts.length === 0) return null;
  const prompt = prompts[Math.min(index, prompts.length - 1)];
  const quoted = quotable.find((item) => prompt.includes(item.title));

  function go(step: number) {
    setIndex((i) => (i + step + prompts.length) % prompts.length);
    setAnswer("");
    setSave({ kind: "idle" });
  }

  async function saveAnswer() {
    if (!answer.trim() || save.kind === "saving") return;
    setSave({ kind: "saving" });
    try {
      const note = await api.createNote({
        title: `Thinking about ${label}`,
        content: `${prompt}\n\n${answer.trim()}`,
        source_type: "manual",
      });
      setSave({ kind: "saved", noteId: note.id });
      setAnswer("");
    } catch (err) {
      setSave({ kind: "error", message: err instanceof ApiError ? err.message : "Couldn't save your answer." });
    }
  }

  return (
    <section aria-labelledby="think-heading" className="rounded-2xl bg-delphi-light px-8 py-7">
      <div className="flex items-center justify-between gap-4">
        <h2 id="think-heading" className="text-sm font-medium text-delphi">
          Think about this
        </h2>
        {prompts.length > 1 && (
          <div className="flex items-center gap-1 text-sm text-stone-500">
            <button type="button" onClick={() => go(-1)} aria-label="Previous question" className="rounded-lg p-1.5 hover:bg-white focus-visible:outline-2 focus-visible:outline-delphi">
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <span aria-live="polite">
              {index + 1} of {prompts.length}
            </span>
            <button type="button" onClick={() => go(1)} aria-label="Next question" className="rounded-lg p-1.5 hover:bg-white focus-visible:outline-2 focus-visible:outline-delphi">
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}
      </div>

      <p className="mt-4 max-w-3xl text-2xl leading-snug font-medium tracking-tight text-stone-900">{prompt}</p>
      {quoted && (
        <p className="mt-3 text-sm text-stone-600">
          From{" "}
          <a href={quoted.url} target="_blank" rel="noopener noreferrer" className="font-medium text-delphi underline-offset-2 hover:underline">
            {quoted.source}
          </a>
          . Open it, then come back and answer.
        </p>
      )}

      <form
        className="mt-5 flex max-w-3xl flex-col gap-3 sm:flex-row sm:items-start"
        onSubmit={(e) => {
          e.preventDefault();
          void saveAnswer();
        }}
      >
        <label htmlFor="think-answer" className="sr-only">
          Your answer
        </label>
        <textarea
          id="think-answer"
          value={answer}
          onChange={(e) => {
            setAnswer(e.target.value);
            if (save.kind !== "saving") setSave({ kind: "idle" });
          }}
          rows={2}
          placeholder="Write what you think, even one sentence."
          className="min-h-[3.25rem] flex-1 resize-y rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm outline-none focus:border-delphi"
        />
        <button
          type="submit"
          disabled={!answer.trim() || save.kind === "saving"}
          className="flex items-center justify-center gap-2 rounded-xl bg-delphi px-4 py-2.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-delphi"
        >
          {save.kind === "saving" && <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />}
          Save as a note
        </button>
      </form>
      <div aria-live="polite" className="mt-2 text-sm">
        {save.kind === "saved" && (
          <p className="text-emerald-700">
            Saved.{" "}
            <Link href={`/notes?note=${save.noteId}`} className="font-medium underline">
              Open the note
            </Link>
          </p>
        )}
        {save.kind === "error" && (
          <p role="alert" className="text-red-600">
            {save.message}
          </p>
        )}
      </div>
    </section>
  );
}
