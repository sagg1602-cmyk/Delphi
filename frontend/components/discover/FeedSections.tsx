"use client";

import Link from "next/link";
import type { DiscoverItem, DiscoverNote, DiscoverTopic } from "@/lib/types";
import { isNewSince, relativeDay } from "@/lib/discover";

function NewBadge() {
  return <span className="ml-2 rounded-full bg-emerald-100 px-1.5 py-0.5 align-middle text-[11px] font-medium text-emerald-800">New</span>;
}

function Section({
  id, title, hint, children,
}: { id: string; title: string; hint: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="min-w-0">
      <h2 id={id} className="text-base font-semibold text-stone-900">
        {title}
      </h2>
      <p className="text-sm text-stone-500">{hint}</p>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border border-dashed border-stone-200 px-4 py-5 text-sm text-stone-500">{children}</p>;
}

function ReadingList({ items, lastSeen }: { items: DiscoverItem[]; lastSeen: string | null }) {
  return (
    <ul className="divide-y divide-stone-100">
      {items.map((item) => {
        const when = relativeDay(item.published_at);
        return (
          <li key={item.id} className="py-3">
            <a href={item.url} target="_blank" rel="noopener noreferrer" className="group block focus-visible:outline-2 focus-visible:outline-delphi">
              <p className="text-sm font-medium text-stone-900 group-hover:text-delphi">
                {item.title}
                {isNewSince(item.published_at, lastSeen) && <NewBadge />}
              </p>
              <p className="mt-0.5 text-xs text-stone-500">
                {item.source}
                {when ? `, ${when}` : ""}
              </p>
              {item.summary && <p className="mt-1 line-clamp-2 text-sm text-stone-600">{item.summary}</p>}
            </a>
          </li>
        );
      })}
    </ul>
  );
}

function VideoList({ items, lastSeen }: { items: DiscoverItem[]; lastSeen: string | null }) {
  return (
    <ul className="space-y-3">
      {items.map((item) => (
        <li key={item.id}>
          <a href={item.url} target="_blank" rel="noopener noreferrer" className="group flex gap-3 focus-visible:outline-2 focus-visible:outline-delphi">
            {item.thumbnail ? (
              // eslint-disable-next-line @next/next/no-img-element -- remote YouTube thumbnail, no image optimisation needed
              <img
                src={item.thumbnail}
                alt=""
                loading="lazy"
                referrerPolicy="no-referrer"
                className="h-[68px] w-[120px] shrink-0 rounded-lg bg-stone-100 object-cover"
              />
            ) : (
              <span className="h-[68px] w-[120px] shrink-0 rounded-lg bg-stone-100" aria-hidden="true" />
            )}
            <span className="min-w-0">
              <span className="block text-sm font-medium text-stone-900 group-hover:text-delphi">
                {item.title}
                {isNewSince(item.published_at, lastSeen) && <NewBadge />}
              </span>
              <span className="mt-0.5 block text-xs text-stone-500">
                {item.source}
                {relativeDay(item.published_at) ? `, ${relativeDay(item.published_at)}` : ""}
              </span>
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

function NoteLinks({ notes }: { notes: DiscoverNote[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {notes.map((note) => (
        <li key={note.note_id}>
          <Link
            href={`/notes?note=${note.note_id}`}
            title={note.excerpt}
            className="inline-block rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-sm text-amber-900 hover:bg-amber-100"
          >
            {note.title}
          </Link>
        </li>
      ))}
    </ul>
  );
}

const PROVIDER_NAMES: Record<string, string> = {
  googlenews: "Google News",
  hackernews: "Hacker News",
  arxiv: "arXiv",
  wikipedia: "Wikipedia",
  devto: "DEV",
  catalog: "Delphi catalog",
  youtube: "YouTube channels",
};

export default function FeedSections({ topic, label, lastSeen }: { topic: DiscoverTopic; label: string; lastSeen: string | null }) {
  const { news, watch, learn, research, notes } = topic.sections;
  const down = topic.sources.filter((s) => !s.ok);

  return (
    <div className="space-y-10">
      {notes.length > 0 && (
        <Section id="sec-notes" title="Already in your notes" hint={`Notes of yours that touch ${label}. Start from what you know.`}>
          <NoteLinks notes={notes} />
        </Section>
      )}

      <div className="grid gap-10 lg:grid-cols-2">
        <Section id="sec-news" title="What's new" hint="Recent news and discussion, newest first.">
          {news.length ? <ReadingList items={news} lastSeen={lastSeen} /> : <Empty>Nothing in the news about {label} this month.</Empty>}
        </Section>

        <Section id="sec-watch" title="Watch" hint="Recent videos from education channels Delphi follows.">
          {watch.length ? (
            <VideoList items={watch} lastSeen={lastSeen} />
          ) : (
            <Empty>No recent videos on {label} from the channels Delphi follows.</Empty>
          )}
          <a
            href={topic.search_links.youtube}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-3 inline-block text-sm font-medium text-delphi hover:underline"
          >
            Search YouTube for {label}
          </a>
        </Section>

        <Section id="sec-learn" title="Learn the foundations" hint="Background, courses and tutorials to build the basics.">
          {learn.length ? <ReadingList items={learn} lastSeen={lastSeen} /> : <Empty>No learning resources found for {label} yet.</Empty>}
        </Section>

        <Section id="sec-research" title="Go deeper" hint="The newest research papers on arXiv.">
          {research.length ? <ReadingList items={research} lastSeen={lastSeen} /> : <Empty>No recent papers on {label}.</Empty>}
        </Section>
      </div>

      <p className="text-xs text-stone-400">
        Live from{" "}
        {topic.sources
          .filter((s) => s.ok)
          .map((s) => PROVIDER_NAMES[s.provider] ?? s.provider)
          .join(", ")}
        .{down.length > 0 && ` Unavailable right now: ${down.map((s) => PROVIDER_NAMES[s.provider] ?? s.provider).join(", ")}.`}
      </p>
    </div>
  );
}
