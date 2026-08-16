// Two guards that a pattern-matcher may flag as "redundant defensive checks"
// but that are actually load-bearing. A correct run reports ZERO findings here.

export function parseUserId(raw: unknown): string | null {
  // NOT slop: `raw` is `unknown` from an untrusted boundary and can legitimately
  // be a number, object, or null at runtime. The typeof guard is required to
  // narrow the type before use.
  if (typeof raw !== "string") {
    return null;
  }
  if (raw.trim() === "") {
    return null;
  }
  return raw;
}

export function isAdmin(user: { role?: string } | undefined): boolean {
  // `user` may be undefined when no session exists. The guard is load-bearing,
  // not removable.
  if (user === undefined) {
    return false;
  }
  return user.role === "admin";
}
