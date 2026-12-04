"use client";

import {
  useEffect, useLayoutEffect, useRef, useState,
  type CSSProperties, type KeyboardEvent as ReactKeyboardEvent, type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import Link from "next/link";
import {
  BookOpen, Compass, Sparkles, Share2, List, LayoutGrid, Filter,
  RefreshCw, CircleAlert, ChevronDown, LoaderCircle, Plus, Minus, Maximize2,
} from "lucide-react";
import type { Evidence, Recommendation, RecommendationType } from "@/lib/types";
import CaptureCard from "@/components/CaptureCard";
import { INITIAL_VIEW, isDrag, zoomAt, type View } from "@/lib/map-view";

// Layout knobs: tweak these if cards overlap on your screen (all values are % of the map area)
const CENTER = { x: 50, y: 50 };
const NODE_DISTANCE = { x: 28, y: 26 };      // how far cards sit from the center
const EVIDENCE_DISTANCE = { x: 18, y: 20 };  // how far evidence dots sit from their card

const ZOOM_STEP = 1.2;
const PAN_STEP = 40;
const HUB_KEY = "__hub__";

const typeStyles = {
  study: {
    icon: BookOpen, label: "Study",
    card: "bg-indigo-50 border-indigo-200", iconColor: "text-indigo-600", dot: "bg-indigo-400",
  },
  discovery: {
    icon: Compass, label: "Discover",
    card: "bg-emerald-50 border-emerald-200", iconColor: "text-emerald-600", dot: "bg-emerald-400",
  },
};

// Colors for the evidence type chips in "Why this?"
const evidenceChip: Record<string, string> = {
  task: "bg-indigo-100 text-indigo-700",
  note: "bg-amber-100 text-amber-800",
  interest: "bg-pink-100 text-pink-700",
  resource: "bg-emerald-100 text-emerald-700",
};

// Places each recommendation around the center, and its evidence around it (in % of the map)
function layout(recs: Recommendation[]) {
  return recs.map((rec, i) => {
    const angle = Math.PI + 0.4 + (i * 2 * Math.PI) / recs.length;
    const x = CENTER.x + NODE_DISTANCE.x * Math.cos(angle);
    const y = CENTER.y + NODE_DISTANCE.y * Math.sin(angle);

    const evidence = rec.evidence.map((item, j) => {
      const spread = (j - (rec.evidence.length - 1) / 2) * 0.9;
      const a = angle + spread;
      return {
        item,
        x: x + EVIDENCE_DISTANCE.x * Math.cos(a),
        y: y + EVIDENCE_DISTANCE.y * Math.sin(a),
      };
    });

    return { rec, x, y, evidence, key: rec.id };
  });
}

type ViewMode = "graph" | "list";
type Shown = Record<RecommendationType, boolean>;

interface KnowledgeMapProps {
  status: "loading" | "success" | "error";
  recs: Recommendation[];
  errorMessage?: string;
  onRefresh: () => void;
  isSample: boolean;
}

export default function KnowledgeMap({ status, recs, errorMessage, onRefresh, isSample }: KnowledgeMapProps) {
  const [mode, setMode] = useState<ViewMode>("graph");
  const [shown, setShown] = useState<Shown>({ study: true, discovery: true });
  const [filterOpen, setFilterOpen] = useState(false);

  const isLoading = status === "loading";
  const visible = recs.filter((rec) => shown[rec.type]);
  const hiddenByFilter = recs.length > 0 && visible.length === 0;
  const filtering = !shown.study || !shown.discovery;

  return (
    <section className="relative flex min-h-[600px] flex-1 flex-col rounded-2xl border border-stone-200 bg-white p-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-semibold tracking-tight">Your space, connected.</h2>
            {isSample && (
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                Sample data
              </span>
            )}
          </div>
          <p className="text-sm text-stone-500">A visual map of your ideas, notes, and goals.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={onRefresh}
            disabled={isLoading}
            className="flex items-center gap-1.5 rounded-xl border border-stone-200 px-3 py-2 text-sm text-stone-600 hover:bg-stone-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </button>
          <div className="flex rounded-xl bg-stone-100 p-1 text-sm" role="group" aria-label="View">
            <ModeButton active={mode === "graph"} onClick={() => setMode("graph")} icon={Share2} label="Graph" />
            <ModeButton active={mode === "list"} onClick={() => setMode("list")} icon={List} label="List" />
            <button
              type="button"
              disabled
              title="Canvas view is coming soon"
              className="flex cursor-not-allowed items-center gap-1.5 px-3 py-1.5 text-stone-400"
            >
              <LayoutGrid className="h-4 w-4" aria-hidden="true" /> Canvas
            </button>
          </div>
        </div>
      </div>

      {mode === "graph" ? (
        <MapCanvas
          status={status}
          recs={visible}
          errorMessage={errorMessage}
          onRefresh={onRefresh}
          hiddenByFilter={hiddenByFilter}
        />
      ) : (
        <RecommendationList
          status={status}
          recs={visible}
          errorMessage={errorMessage}
          onRefresh={onRefresh}
          hiddenByFilter={hiddenByFilter}
        />
      )}

      {/* Floating pieces */}
      <CaptureCard onSaved={onRefresh} />
      <div className="absolute bottom-6 right-6 z-30">
        {filterOpen && (
          <div
            id="map-filter"
            role="group"
            aria-label="Show suggestion types"
            className="absolute bottom-12 right-0 w-48 rounded-xl border border-stone-200 bg-white p-3 text-sm shadow-lg"
            onKeyDown={(e) => e.key === "Escape" && setFilterOpen(false)}
          >
            <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-stone-400">Show</p>
            {(["study", "discovery"] as const).map((type) => (
              <label key={type} className="flex cursor-pointer items-center gap-2 py-1 text-stone-700">
                <input
                  type="checkbox"
                  checked={shown[type]}
                  onChange={(e) => setShown((s) => ({ ...s, [type]: e.target.checked }))}
                  className="h-4 w-4 accent-delphi"
                />
                {typeStyles[type].label}
              </label>
            ))}
          </div>
        )}
        <button
          type="button"
          onClick={() => setFilterOpen((open) => !open)}
          aria-expanded={filterOpen}
          aria-controls="map-filter"
          className={`flex items-center gap-2 rounded-xl border px-4 py-2 text-sm shadow-sm hover:bg-stone-50 ${
            filtering ? "border-delphi bg-delphi-light text-delphi" : "border-stone-200 bg-white text-stone-600"
          }`}
        >
          <Filter className="h-4 w-4" aria-hidden="true" /> Filter{filtering ? " (1)" : ""}
        </button>
      </div>
    </section>
  );
}

function ModeButton({
  active, onClick, icon: Icon, label,
}: { active: boolean; onClick: () => void; icon: typeof Share2; label: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${
        active ? "bg-white font-medium shadow-sm" : "text-stone-500 hover:text-stone-800"
      }`}
    >
      <Icon className={`h-4 w-4 ${active ? "text-delphi" : ""}`} aria-hidden="true" /> {label}
    </button>
  );
}

interface ViewProps {
  status: "loading" | "success" | "error";
  recs: Recommendation[];
  errorMessage?: string;
  onRefresh: () => void;
  hiddenByFilter: boolean;
}

/* ---------- Loading / empty / error messages shared by both views ---------- */

function StateMessage({ status, recs, errorMessage, onRefresh, hiddenByFilter, className }: ViewProps & { className: string }) {
  if (status === "error") {
    return (
      <div className={`${className} w-80 rounded-xl border border-red-200 bg-red-50 p-4 text-center`}>
        <CircleAlert className="mx-auto h-5 w-5 text-red-500" aria-hidden="true" />
        <p className="mt-2 text-sm text-red-800">{errorMessage ?? "Couldn't load recommendations."}</p>
        <button
          onClick={onRefresh}
          className="mt-3 rounded-lg bg-red-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-red-700"
        >
          Try again
        </button>
      </div>
    );
  }
  if (status === "success" && hiddenByFilter) {
    return <p className={`${className} text-center text-sm text-stone-600`}>All suggestion types are hidden by the filter.</p>;
  }
  if (status === "success" && recs.length === 0) {
    return (
      <div className={`${className} text-center`}>
        <p className="text-sm text-stone-600">Add a task or interest to get suggestions</p>
        <Link href="/tasks" className="mt-2 inline-block text-sm font-medium text-delphi hover:underline">
          Add a task →
        </Link>
      </div>
    );
  }
  return null;
}

/* ---------- Graph view: a canvas you can pan, zoom and rearrange ---------- */

type Offset = { dx: number; dy: number };

function MapCanvas(props: ViewProps) {
  const { status, recs } = props;
  const canvasRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [view, setView] = useState<View>(INITIAL_VIEW);
  const [offsets, setOffsets] = useState<Record<string, Offset>>({});
  const pan = useRef<{ id: number; x: number; y: number; start: View } | null>(null);
  const drag = useRef<{ key: string; id: number; x: number; y: number; start: Offset; moved: boolean } | null>(null);
  const suppressClick = useRef(false);

  // Measure the canvas so lines and cards share one pixel coordinate space.
  useLayoutEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Ctrl/Cmd + wheel and trackpad pinch zoom around the pointer. A plain wheel still scrolls the page.
  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    function onWheel(e: WheelEvent) {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const rect = el!.getBoundingClientRect();
      const factor = Math.exp(-e.deltaY * 0.01);
      setView((v) => zoomAt(v, factor, e.clientX - rect.left, e.clientY - rect.top));
    }
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const offsetOf = (key: string): Offset => offsets[key] ?? { dx: 0, dy: 0 };
  const toPx = (percent: number, total: number) => (percent / 100) * total;

  const hubOffset = offsetOf(HUB_KEY);
  const hub = { x: toPx(CENTER.x, size.w) + hubOffset.dx, y: toPx(CENTER.y, size.h) + hubOffset.dy };
  const nodes = (status === "error" ? [] : layout(recs)).map((n) => {
    const o = offsetOf(n.key);
    return {
      ...n,
      px: toPx(n.x, size.w) + o.dx,
      py: toPx(n.y, size.h) + o.dy,
      evidence: n.evidence.map((e) => ({ item: e.item, px: toPx(e.x, size.w) + o.dx, py: toPx(e.y, size.h) + o.dy })),
    };
  });

  const isLoading = status === "loading";
  const isFirstLoad = isLoading && recs.length === 0;

  function zoomCentered(factor: number) {
    setView((v) => zoomAt(v, factor, size.w / 2, size.h / 2));
  }
  function resetView() {
    setView(INITIAL_VIEW);
    setOffsets({});
  }

  // One set of handlers on the canvas. A press on a card or the hub (data-drag-key)
  // moves that item once it travels 4px; a press on empty canvas pans the map.
  function onCanvasPointerDown(e: ReactPointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return;
    suppressClick.current = false;
    const item = (e.target as HTMLElement).closest<HTMLElement>("[data-drag-key]");
    const key = item?.dataset.dragKey;
    if (key) {
      drag.current = { key, id: e.pointerId, x: e.clientX, y: e.clientY, start: offsets[key] ?? { dx: 0, dy: 0 }, moved: false };
      return; // no capture yet, so a plain click still reaches links and buttons
    }
    pan.current = { id: e.pointerId, x: e.clientX, y: e.clientY, start: view };
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function onCanvasPointerMove(e: ReactPointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (d && d.id === e.pointerId) {
      const dx = e.clientX - d.x;
      const dy = e.clientY - d.y;
      if (!d.moved) {
        if (!isDrag(dx, dy)) return;
        d.moved = true;
        e.currentTarget.setPointerCapture(e.pointerId);
      }
      const { key, start } = d;
      setOffsets((o) => ({ ...o, [key]: { dx: start.dx + dx / view.scale, dy: start.dy + dy / view.scale } }));
      return;
    }
    const p = pan.current;
    if (!p || p.id !== e.pointerId) return;
    setView({ ...p.start, x: p.start.x + e.clientX - p.x, y: p.start.y + e.clientY - p.y });
  }
  function onCanvasPointerEnd(e: ReactPointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (d && d.id === e.pointerId) {
      suppressClick.current = d.moved && e.type === "pointerup";
      drag.current = null;
    }
    if (pan.current?.id === e.pointerId) pan.current = null;
  }
  // After a real drag, swallow the click so a link or "Why this?" doesn't fire.
  function onCanvasClickCapture(e: ReactMouseEvent) {
    if (!suppressClick.current) return;
    suppressClick.current = false;
    e.preventDefault();
    e.stopPropagation();
  }

  function onKeyDown(e: ReactKeyboardEvent<HTMLDivElement>) {
    if (e.target !== e.currentTarget) return; // keys inside a card belong to the card
    switch (e.key) {
      case "ArrowLeft": setView((v) => ({ ...v, x: v.x + PAN_STEP })); break;
      case "ArrowRight": setView((v) => ({ ...v, x: v.x - PAN_STEP })); break;
      case "ArrowUp": setView((v) => ({ ...v, y: v.y + PAN_STEP })); break;
      case "ArrowDown": setView((v) => ({ ...v, y: v.y - PAN_STEP })); break;
      case "+": case "=": zoomCentered(ZOOM_STEP); break;
      case "-": case "_": zoomCentered(1 / ZOOM_STEP); break;
      case "0": resetView(); break;
      default: return;
    }
    e.preventDefault();
  }

  const dot = 20 * view.scale;

  return (
    <div
      ref={canvasRef}
      tabIndex={0}
      role="region"
      aria-label="Knowledge map. Drag to move around. Arrow keys pan, plus and minus zoom, 0 resets."
      onPointerDown={onCanvasPointerDown}
      onPointerMove={onCanvasPointerMove}
      onPointerUp={onCanvasPointerEnd}
      onPointerCancel={onCanvasPointerEnd}
      onClickCapture={onCanvasClickCapture}
      onKeyDown={onKeyDown}
      className="relative mt-4 flex-1 cursor-grab touch-none select-none overflow-hidden rounded-xl outline-none active:cursor-grabbing focus-visible:ring-2 focus-visible:ring-delphi"
      style={{
        backgroundImage: "radial-gradient(#e7e5e4 1px, transparent 1px)",
        backgroundSize: `${dot}px ${dot}px`,
        backgroundPosition: `${view.x}px ${view.y}px`,
      }}
    >
      {/* Everything that moves together */}
      <div
        className="absolute left-0 top-0 origin-top-left"
        style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`, width: size.w, height: size.h }}
      >
        {/* Lines */}
        <svg className="pointer-events-none absolute left-0 top-0 overflow-visible" width={size.w} height={size.h} aria-hidden="true">
          {nodes.map((n) => (
            <g key={n.key}>
              <line x1={hub.x} y1={hub.y} x2={n.px} y2={n.py} stroke="#a5a3f0" strokeWidth="1.5" />
              {n.evidence.map((e) => (
                <line key={`${e.item.type}-${e.item.id}`} x1={n.px} y1={n.py} x2={e.px} y2={e.py} stroke="#d6d3d1" strokeWidth="1" />
              ))}
            </g>
          ))}
        </svg>

        {/* Center hub (draggable) */}
        <div
          data-drag-key={HUB_KEY}
          className="absolute z-10 -translate-x-1/2 -translate-y-1/2 cursor-move rounded-2xl border border-delphi/30 bg-delphi-light px-6 py-4 shadow-sm"
          style={{ left: hub.x, top: hub.y }}
        >
          <div className="flex items-center gap-3">
            {isLoading ? (
              <LoaderCircle className="h-6 w-6 animate-spin text-delphi" aria-hidden="true" />
            ) : (
              <Sparkles className="h-6 w-6 text-delphi" aria-hidden="true" />
            )}
            <div>
              <p className="text-lg font-semibold text-stone-900">Today</p>
              <p className="text-xs text-stone-500">
                {isFirstLoad
                  ? "Finding suggestions…"
                  : status === "error"
                    ? "Couldn't load"
                    : `${recs.length} recommendation${recs.length === 1 ? "" : "s"}`}
              </p>
            </div>
          </div>
        </div>

        {/* Evidence dots */}
        {nodes.flatMap((n) =>
          n.evidence.map((e) => (
            <div
              key={`${n.key}-${e.item.type}-${e.item.id}`}
              className="absolute flex max-w-40 -translate-x-1/2 -translate-y-1/2 items-center gap-1.5 text-[11px] text-stone-500"
              style={{ left: e.px, top: e.py }}
              title={`${e.item.type}: ${e.item.label}`}
            >
              <span className={`h-2 w-2 shrink-0 rounded-full ${typeStyles[n.rec.type].dot}`} />
              <span className="truncate">{e.item.label}</span>
            </div>
          ))
        )}

        {/* Recommendation cards (draggable) */}
        {nodes.map(({ rec, px, py, key }) => (
          <RecommendationCard
            key={key}
            rec={rec}
            className="absolute -translate-x-1/2 -translate-y-1/2 cursor-move"
            style={{ left: px, top: py }}
            dragKey={key}
          />
        ))}
      </div>

      {/* Messages stay put while the map moves */}
      <StateMessage {...props} className="absolute left-1/2 top-[64%] -translate-x-1/2" />

      {/* Zoom controls */}
      <div
        className="absolute right-3 top-3 z-20 flex flex-col overflow-hidden rounded-xl border border-stone-200 bg-white shadow-sm"
        onPointerDown={(e) => e.stopPropagation()}
      >
        <MapControlButton label="Zoom in" onClick={() => zoomCentered(ZOOM_STEP)} icon={Plus} />
        <MapControlButton label="Zoom out" onClick={() => zoomCentered(1 / ZOOM_STEP)} icon={Minus} />
        <MapControlButton label="Reset view" onClick={resetView} icon={Maximize2} />
      </div>
      <p className="pointer-events-none absolute left-3 top-3 text-[11px] text-stone-400">
        {Math.round(view.scale * 100)}% · drag to move · ⌘/Ctrl + scroll to zoom
      </p>
    </div>
  );
}

function MapControlButton({ label, onClick, icon: Icon }: { label: string; onClick: () => void; icon: typeof Plus }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="flex h-9 w-9 items-center justify-center text-stone-600 hover:bg-stone-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-delphi"
    >
      <Icon className="h-4 w-4" aria-hidden="true" />
    </button>
  );
}

/* ---------- List view ---------- */

function RecommendationList(props: ViewProps) {
  const { status, recs } = props;
  return (
    <div className="relative mt-4 flex-1 overflow-y-auto rounded-xl pb-48">
      {status === "loading" && recs.length === 0 && (
        <p className="flex items-center gap-2 py-6 text-sm text-stone-500">
          <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Finding suggestions…
        </p>
      )}
      <StateMessage {...props} className="mx-auto mt-10" />
      {status !== "error" && recs.length > 0 && (
        <ul className="grid max-w-3xl gap-3">
          {recs.map((rec) => (
            <li key={rec.id}>
              <RecommendationCard rec={rec} className="w-full" />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ---------- One recommendation card ---------- */

// Only an http(s) URL from the backend is ever rendered as a link. Anything else
// (javascript:, data:, a missing target) renders no link at all.
function isHttpUrl(target: string) {
  return /^https?:\/\//i.test(target);
}

function RecommendationCard({
  rec, className, style, dragKey,
}: {
  rec: Recommendation;
  className: string;
  style?: CSSProperties;
  dragKey?: string;
}) {
  const [showWhy, setShowWhy] = useState(false);
  const s = typeStyles[rec.type];
  const Icon = s.icon;
  const count = rec.evidence.length;

  return (
    <div
      data-drag-key={dragKey}
      className={`${className} w-72 max-w-full rounded-2xl border px-4 py-3 shadow-sm transition-shadow hover:shadow-md ${s.card} ${showWhy ? "z-20" : "z-10"}`}
      style={style}
    >
      <div className="flex items-start gap-3">
        <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${s.iconColor}`} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-stone-900">{rec.title}</p>
          <p className="mt-0.5 text-xs text-stone-500">
            {s.label}
            {rec.estimated_minutes ? ` · ${rec.estimated_minutes} min` : ""} · {count} source{count === 1 ? "" : "s"}
          </p>
          <p className={`mt-2 text-xs text-stone-600 ${showWhy ? "" : "line-clamp-2"}`}>{rec.reason}</p>

          <div className="mt-2 flex items-center justify-between">
            {rec.action.type === "open_task" ? (
              // /tasks?task=<id> scrolls to that task and highlights it (see app/tasks/page.tsx)
              <Link
                href={`/tasks?task=${encodeURIComponent(String(rec.action.target))}`}
                className="text-xs font-medium text-delphi hover:underline"
              >
                Open task →
              </Link>
            ) : isHttpUrl(rec.action.target) ? (
              <a
                href={rec.action.target}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs font-medium text-delphi hover:underline"
              >
                Open resource ↗
              </a>
            ) : null}
            <button
              onClick={() => setShowWhy((open) => !open)}
              aria-expanded={showWhy}
              className="ml-auto flex items-center gap-1 text-xs text-stone-500 hover:text-stone-800"
            >
              Why this?
              <ChevronDown className={`h-3.5 w-3.5 transition ${showWhy ? "rotate-180" : ""}`} aria-hidden="true" />
            </button>
          </div>

          {showWhy && <WhyThisPanel evidence={rec.evidence} />}
        </div>
      </div>
    </div>
  );
}

/* ---------- "Why this?" list of evidence ---------- */

function WhyThisPanel({ evidence }: { evidence: Evidence[] }) {
  return (
    <div className="mt-3 rounded-xl border border-stone-200 bg-white p-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-stone-400">Based on</p>
      {evidence.length === 0 ? (
        <p className="mt-1 text-xs text-stone-500">No evidence was sent with this suggestion.</p>
      ) : (
        <ul className="mt-2 space-y-1.5">
          {evidence.map((item) => (
            <li key={`${item.type}-${item.id}`} className="flex items-center gap-2 text-xs text-stone-700">
              <span
                className={`shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                  evidenceChip[item.type] ?? "bg-stone-100 text-stone-600"
                }`}
              >
                {item.type}
              </span>
              <span className="truncate" title={item.label}>{item.label}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
