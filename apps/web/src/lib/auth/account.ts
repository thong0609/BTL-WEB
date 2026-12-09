import type { AuthUser } from "./session";

// Vietnamese labels for what the account page shows. The server only sends the codes.

const ROLE_LABELS: Record<AuthUser["role"], string> = {
  CUSTOMER: "Khách hàng",
  ADMIN: "Quản trị viên",
};

const STATUS_LABELS: Record<AuthUser["status"], string> = {
  ACTIVE: "Đang hoạt động",
  DISABLED: "Đã bị khóa",
};

export function roleLabel(role: AuthUser["role"]): string {
  return ROLE_LABELS[role] ?? "Không xác định";
}

export function statusLabel(status: AuthUser["status"]): string {
  return STATUS_LABELS[status] ?? "Không xác định";
}
