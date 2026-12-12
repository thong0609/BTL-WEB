import type { Messages } from "@/i18n/messages";
import type { AuthUser } from "./session";

// Labels for what the account page shows. The server only sends the codes.

export function roleLabel(role: AuthUser["role"], m: Messages): string {
  return Object.hasOwn(m.account.roles, role) ? m.account.roles[role] : m.account.unknown;
}

export function statusLabel(status: AuthUser["status"], m: Messages): string {
  return Object.hasOwn(m.account.statuses, status) ? m.account.statuses[status] : m.account.unknown;
}
