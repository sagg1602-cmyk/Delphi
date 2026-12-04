"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { CircleAlert, LoaderCircle, Plus } from "lucide-react";
import { api, ApiError } from "@/lib/api-client";
import { useApiData } from "@/lib/use-api-data";
import { getDevUser, resolveDevUser } from "@/lib/dev-user";
import { readLastSeen, writeLastSeen } from "@/lib/discover";
import type { DiscoverFeed, Interest } from "@/lib/types";
import ThinkPanel from "@/components/discover/ThinkPanel";
import FeedSections from "@/components/discover/FeedSections";

// The last answer we got, tagged with the request it answers. Loading is derived:
// the current request has no answer yet.
type FeedResult = { key: string; data?: DiscoverFeed; error?: string };

const noSubscribe = () => () => {};
const envDefaultUser = () => resolveDevUser(null, process.env.NEXT_PUBLIC_DEV_USER);
const MAX_SELECTED = 2;

function labelFor(parts: string[]) {
  return parts.length > 1 ? `${parts[0]} and ${parts[1]}` : parts[0] ?? "";
}

export default function DiscoverPage() {
  const user = useSyncExternalStore(noSubscribe, getDevUser, envDefaultUser);
  const interests = useApiData(api.listInterests);
  const active = (interests.data ?? []).filter((i: Interest) => i.active);

  const [chosen, setChosen] = useState<string[]>([]);
  const [custom, setCustom] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [saveMsg, setSaveMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [result, setResult] = useState<FeedResult | null>(null);
  const [version, setVersion] = useState(0);
  const recordedVisit = useRef(false);
  // When the previous visit was, for "New" badges. Read once; switching dev user reloads the page.
  const [lastSeen] = useState<string | null>(() => (typeof window === "undefined" ? null : readLastSeen(getDevUser())));

  // Until the student picks, explore their first interest.
  const firstActive = active[0]?.name;
  const selected = chosen.length ? chosen : firstActive ? [firstActive] : [];

  const parts = custom ? [custom] : selected;
  const topic = parts.join(" + ");
  const label = labelFor(parts);
  const requestKey = `${topic}#${version}`;
  const answered = result?.key === requestKey ? result : null;

  useEffect(() => {
    if (!topic) return;
    let cancelled = false;
    api
      .getDiscoverFeed(topic)
      .then((data) => {
        if (cancelled) return;
        setResult({ key: requestKey, data });
        if (!recordedVisit.current) {
          recordedVisit.current = true;
          writeLastSeen(user, new Date().toISOString()); // the next visit compares against now
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) setResult({ key: requestKey, error: err instanceof ApiError ? err.message : "Couldn't load Discover." });
      });
    return () => {
      cancelled = true;
    };
  }, [topic, requestKey, user]);

  const retry = useCallback(() => setVersion((v) => v + 1), []);

  function toggle(name: string) {
    setCustom(null);
    const current = selected;
    if (current.includes(name)) {
      if (current.length > 1) setChosen(current.filter((n) => n !== name));
      return;
    }
    setChosen([...current, name].slice(-MAX_SELECTED));
  }

  function explore() {
    const text = draft.trim();
    if (text.length < 2) return;
    setCustom(text);
    setSaveMsg(null);
  }

  async function saveAsInterest() {
    if (!custom) return;
    try {
      await api.createInterest({ name: custom });
      interests.reload();
      setChosen([custom]);
      setCustom(null);
      setDraft("");
      setSaveMsg({ ok: true, text: `Saved “${custom}” as an interest. It now shapes Today too.` });
    } catch (err) {
      const text = err instanceof ApiError && err.status === 409 ? "You already follow that interest." : err instanceof ApiError ? err.message : "Couldn't save the interest.";
      setSaveMsg({ ok: false, text });
    }
  }

  const current = answered?.data?.topics[0];
  const quotable = current ? [...current.sections.news, ...current.sections.research] : [];

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-8 pb-16">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">Discover</h1>
        <p className="mt-1 max-w-2xl text-stone-600">
          Fresh reading, research and videos for what you are curious about, and a question to keep you thinking.
        </p>
      </header>

      {/* Topic picker */}
      <section aria-label="Choose what to explore" className="flex flex-col gap-3">
        {interests.status === "error" && (
          <p role="alert" className="text-sm text-red-600">
            {interests.error.message}{" "}
            <button onClick={interests.reload} className="font-medium underline">
              Retry
            </button>
          </p>
        )}
        {active.length > 0 && (
          <div>
            <p className="text-sm text-stone-500">Pick an interest, or two to explore where they meet.</p>
            <div className="mt-2 flex flex-wrap gap-2" role="group" aria-label="Your interests">
              {active.map((i) => {
                const on = !custom && selected.includes(i.name);
                return (
                  <button
                    key={i.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(i.name)}
                    className={`rounded-full border px-3.5 py-1.5 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-delphi ${
                      on ? "border-delphi bg-delphi text-white" : "border-stone-200 bg-white text-stone-700 hover:border-stone-300"
                    }`}
                  >
                    {i.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <form
          className="flex max-w-xl gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            explore();
          }}
        >
          <label htmlFor="explore-topic" className="sr-only">
            Explore a topic
          </label>
          <input
            id="explore-topic"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={80}
            placeholder={active.length ? "Or explore any topic, like machine learning in finance" : "What are you curious about? For example: machine learning"}
            className="flex-1 rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm outline-none focus:border-delphi"
          />
          <button
            type="submit"
            disabled={draft.trim().length < 2}
            className="rounded-xl border border-stone-200 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-40"
          >
            Explore
          </button>
        </form>
        {custom && (
          <p className="flex flex-wrap items-center gap-2 text-sm text-stone-600">
            Exploring “{custom}”.
            <button type="button" onClick={saveAsInterest} className="inline-flex items-center gap-1 font-medium text-delphi hover:underline">
              <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Save as interest
            </button>
            {active.length > 0 && (
              <button type="button" onClick={() => setCustom(null)} className="text-stone-500 hover:underline">
                Back to my interests
              </button>
            )}
          </p>
        )}
        <div aria-live="polite">
          {saveMsg && <p className={`text-sm ${saveMsg.ok ? "text-emerald-700" : "text-red-600"}`}>{saveMsg.text}</p>}
        </div>
      </section>

      {/* No interests and nothing typed yet */}
      {interests.status === "success" && active.length === 0 && !custom && (
        <p className="rounded-2xl border border-dashed border-stone-200 px-6 py-8 text-stone-600">
          Type something you are curious about above. Save it as an interest and Discover will keep finding new
          reading and videos for it.
        </p>
      )}

      {/* Feed */}
      {topic && !answered && (
        <p className="flex items-center gap-2 text-sm text-stone-500" aria-live="polite">
          <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Gathering the latest on {label}…
        </p>
      )}
      {topic && answered?.error && (
        <div role="alert" className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800">
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p>{answered?.error}</p>
            <button onClick={retry} className="mt-2 font-medium underline">
              Try again
            </button>
          </div>
        </div>
      )}
      {current && (
        <>
          <ThinkPanel key={current.topic} label={label} prompts={current.prompts} quotable={quotable} />
          <FeedSections topic={current} label={label} lastSeen={lastSeen} />
        </>
      )}
    </div>
  );
}
