"use client";

import { useSyncExternalStore } from "react";
import { DEV_USERS, getDevUser, resolveDevUser, setDevUser, type DevUser } from "@/lib/dev-user";

// Local development only: picks which dev user the API sees. This is not login.
// The server and the hydrating client both render the env default (the server snapshot
// must never read storage, even in the browser); the stored choice replaces it right
// after hydration, so the two never disagree.
const noSubscribe = () => () => {};
const envDefaultUser = () => resolveDevUser(null, process.env.NEXT_PUBLIC_DEV_USER);

export default function DevUserSwitch() {
  const current = useSyncExternalStore(noSubscribe, getDevUser, envDefaultUser);

  return (
    <label className="flex shrink-0 items-center gap-2 text-xs text-stone-500">
      <span className="whitespace-nowrap">Dev user (local only)</span>
      <select
        value={current}
        onChange={(event) => setDevUser(event.target.value as DevUser)}
        className="rounded-lg border border-dashed border-stone-300 bg-white px-2 py-1.5 text-xs text-stone-700 outline-none focus:border-delphi focus-visible:ring-2 focus-visible:ring-delphi/40"
      >
        {DEV_USERS.map((user) => (
          <option key={user} value={user}>
            {user}
          </option>
        ))}
      </select>
    </label>
  );
}
