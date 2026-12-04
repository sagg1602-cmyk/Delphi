// Local development only: which dev user the API sees. This is NOT login.
// `X-Dev-User` is a development header (see docs/DECISIONS.md, ADR-002).
// Order of precedence: a valid stored choice, then NEXT_PUBLIC_DEV_USER, then dev-user-1.

export const DEV_USERS = ["dev-user-1", "dev-user-2"] as const;
export type DevUser = (typeof DEV_USERS)[number];

export const DEV_USER_STORAGE_KEY = "delphi.devUser";

const FALLBACK_USER: DevUser = "dev-user-1";

function isDevUser(value: string | null | undefined): value is DevUser {
  return DEV_USERS.some((user) => user === value);
}

// Pure, so the rules can be checked without a browser.
export function resolveDevUser(stored: string | null | undefined, envDefault: string | undefined): DevUser {
  if (isDevUser(stored)) return stored;
  if (isDevUser(envDefault)) return envDefault;
  return FALLBACK_USER;
}

// Read at request time, never cached, so a switch takes effect on the next request.
export function getDevUser(): DevUser {
  const envDefault = process.env.NEXT_PUBLIC_DEV_USER;
  if (typeof window === "undefined") return resolveDevUser(null, envDefault);

  let stored: string | null = null;
  try {
    stored = window.localStorage.getItem(DEV_USER_STORAGE_KEY);
  } catch {
    // Storage can be blocked (private window, site data disabled): use the env default.
  }
  return resolveDevUser(stored, envDefault);
}

// Remember the choice, then reload so every page refetches with the new header
// and no previous user's data stays in memory.
export function setDevUser(user: DevUser): void {
  try {
    window.localStorage.setItem(DEV_USER_STORAGE_KEY, user);
  } catch {
    // If storage is blocked the choice cannot persist; the reload falls back to the default.
  }
  window.location.reload();
}
