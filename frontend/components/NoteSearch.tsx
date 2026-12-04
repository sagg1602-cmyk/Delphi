"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { Search, LoaderCircle } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import type { NoteSearchResult } from "@/lib/types";

type SearchState =
  | { kind: "idle" }
  | { kind: "searching" }
  | { kind: "done"; results: NoteSearchResult[] }
  | { kind: "error"; message: string };

const MIN_CHARS = 2;
const DEBOUNCE_MS = 250;

// Top-bar search over your notes (GET /notes/search). ⌘K / Ctrl+K focuses it.
export default function NoteSearch() {
  const router = useRouter();
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [state, setState] = useState<SearchState>({ kind: "idle" });
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);

  // ⌘K / Ctrl+K anywhere focuses the search box.
  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Debounced search; answers that arrive after a newer query are ignored.
  useEffect(() => {
    const q = query.trim();
    if (q.length < MIN_CHARS) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      setState({ kind: "searching" });
      api
        .searchNotes(q)
        .then((results) => {
          if (!cancelled) {
            setState({ kind: "done", results });
            setActive(results.length ? 0 : -1);
          }
        })
        .catch((err: unknown) => {
          if (!cancelled) setState({ kind: "error", message: err instanceof ApiError ? err.message : "Search failed." });
        });
    }, DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  const results = state.kind === "done" ? state.results : [];
  const showList = open && query.trim().length >= MIN_CHARS;

  function choose(result: NoteSearchResult) {
    setOpen(false);
    router.push(`/notes?note=${result.note_id}`);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Escape") {
      setOpen(false);
      return;
    }
    if (!showList || results.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i - 1 + results.length) % results.length);
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      choose(results[active]);
    }
  }

  return (
    <div className="relative flex-1">
      <div className="flex items-center gap-2 rounded-xl border border-stone-200 px-3 py-2 text-sm focus-within:border-delphi">
        {state.kind === "searching" ? (
          <LoaderCircle className="h-4 w-4 animate-spin text-stone-400" aria-hidden="true" />
        ) : (
          <Search className="h-4 w-4 text-stone-400" aria-hidden="true" />
        )}
        <input
          ref={inputRef}
          type="search"
          role="combobox"
          aria-label="Search your notes"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
            if (e.target.value.trim().length < MIN_CHARS) setState({ kind: "idle" });
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={onKeyDown}
          placeholder="Search your notes…"
          className="min-w-0 flex-1 bg-transparent text-stone-800 outline-none placeholder:text-stone-400"
        />
        <kbd className="rounded border border-stone-200 px-1.5 text-xs text-stone-400">⌘K</kbd>
      </div>

      {showList && (
        <div className="absolute left-0 right-0 top-full z-40 mt-2 rounded-xl border border-stone-200 bg-white p-2 shadow-lg">
          {state.kind === "searching" && <p className="px-2 py-2 text-sm text-stone-500">Searching…</p>}
          {state.kind === "error" && (
            <p role="alert" className="px-2 py-2 text-sm text-red-600">
              {state.message}
            </p>
          )}
          {state.kind === "done" && results.length === 0 && (
            <p className="px-2 py-2 text-sm text-stone-500">No notes match “{query.trim()}”.</p>
          )}
          <ul id={listId} role="listbox" aria-label="Matching notes" className="max-h-80 overflow-y-auto">
            {results.map((r, i) => (
              <li
                key={r.note_id}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(r)}
                onMouseEnter={() => setActive(i)}
                className={`cursor-pointer rounded-lg px-2 py-2 ${i === active ? "bg-delphi-light" : ""}`}
              >
                <p className="text-sm font-medium text-stone-900">{r.title}</p>
                <p className="line-clamp-2 text-xs text-stone-500">{r.excerpt}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
