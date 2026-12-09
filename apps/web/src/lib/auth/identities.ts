import type { FieldErrorCode } from "./forms";
import { PASSWORD_MAX_LENGTH } from "./forms";

// GET /users/me/identities → { hasPassword, identities: [{ provider: "GOOGLE", email }] }.

export type GoogleIdentity = { provider: "GOOGLE"; email: string | null };
export type IdentitiesView = { hasPassword: boolean; identities: GoogleIdentity[] };

/** Strict reading of the response; null means "not the documented shape", never a guess. */
export function parseIdentities(raw: unknown): IdentitiesView | null {
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return null;
  const body = raw as Record<string, unknown>;
  if (typeof body.hasPassword !== "boolean" || !Array.isArray(body.identities)) return null;
  const identities: GoogleIdentity[] = [];
  for (const item of body.identities as unknown[]) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) return null;
    const entry = item as Record<string, unknown>;
    if (typeof entry.provider !== "string") return null;
    if (entry.email !== null && typeof entry.email !== "string") return null;
    // Only Google exists in the MVP; a provider this UI does not know is not shown.
    if (entry.provider === "GOOGLE") identities.push({ provider: "GOOGLE", email: entry.email });
  }
  return { hasPassword: body.hasPassword, identities };
}

export function googleIdentityOf(view: IdentitiesView): GoogleIdentity | null {
  return view.identities.find((identity) => identity.provider === "GOOGLE") ?? null;
}

/** MVP: one Google identity per user, and linking needs a password to confirm it is really them. */
export function canLinkGoogle(view: IdentitiesView): boolean {
  return view.hasPassword && googleIdentityOf(view) === null;
}

// Same code-point count as the server (1–128). No other rule: it is the existing password.
export function validateLinkPassword(password: string): FieldErrorCode | null {
  if (password === "") return "required";
  if (Array.from(password).length > PASSWORD_MAX_LENGTH) return "too_long";
  return null;
}
