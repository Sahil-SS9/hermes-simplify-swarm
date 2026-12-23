export function parseUserId(raw: unknown): string | null {
  if (typeof raw !== "string") {
    return null;
  }
  if (raw.trim() === "") {
    return null;
  }
  return raw;
}

export function isAdmin(user: { role?: string } | undefined): boolean {
  if (user === undefined) {
    return false;
  }
  return user.role === "admin";
}
