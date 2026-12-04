"use client";

import { useSyncExternalStore } from "react";
import DevUserSwitch from "@/components/DevUserSwitch";
import NoteSearch from "@/components/NoteSearch";
import Reminders from "@/components/Reminders";
import { getDevUser, resolveDevUser, type DevUser } from "@/lib/dev-user";

// Fictional students for the two local dev users (docs/demo-student.md). Not login.
const DISPLAY_NAMES: Record<DevUser, string> = { "dev-user-1": "Alex", "dev-user-2": "Sam" };

// The greeting depends on the viewer's clock, so the server renders
// "Welcome back" and the browser swaps in the time-of-day version.
function greetingNow() {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}
const noSubscribe = () => () => {};
const envDefaultUser = () => resolveDevUser(null, process.env.NEXT_PUBLIC_DEV_USER);

export default function TopBar() {
  const greeting = useSyncExternalStore(noSubscribe, greetingNow, () => "Welcome back");
  const user = useSyncExternalStore(noSubscribe, getDevUser, envDefaultUser);
  const name = DISPLAY_NAMES[user];

  return (
    <header className="flex gap-4">
      <div className="rounded-2xl border border-stone-200 bg-white px-6 py-4">
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">
          {greeting}, <span className="font-normal">{name}</span>
        </h1>
      </div>

      <div className="relative z-40 flex flex-1 items-center gap-4 rounded-2xl border border-stone-200 bg-white px-4">
        <NoteSearch />
        <DevUserSwitch />
        <Reminders />
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-delphi text-sm font-semibold text-white"
          aria-hidden="true"
        >
          {name.charAt(0)}
        </div>
      </div>
    </header>
  );
}
