import { ApiError } from "../api-client";
import type { FlowOutcome } from "./google-flow";
import type { GoogleErrorCode } from "./google-message";

// Every Google-related sentence the user can see. Server messages are never shown.

export type FlowFailure = "cancelled" | "timeout" | "blocked" | "network" | "no-session";

const CODE_MESSAGES: Record<GoogleErrorCode, string> = {
  ACCOUNT_LINK_REQUIRED:
    "Email Google này đã có tài khoản. Hãy đăng nhập bằng mật khẩu, rồi liên kết Google trong trang Tài khoản.",
  GOOGLE_AUTH_FAILED: "Đăng nhập Google không thành công. Vui lòng thử lại.",
  GOOGLE_EMAIL_UNVERIFIED: "Google báo email này chưa được xác minh. Hãy xác minh email với Google rồi thử lại.",
  GOOGLE_EMAIL_MISMATCH: "Email của tài khoản Google phải trùng với email tài khoản của bạn.",
  GOOGLE_IDENTITY_TAKEN: "Tài khoản Google này đã được liên kết với một tài khoản khác.",
  GOOGLE_ALREADY_LINKED: "Tài khoản của bạn đã được liên kết với Google.",
};

const FAILURE_MESSAGES: Record<FlowFailure, string> = {
  cancelled: "Bạn đã đóng cửa sổ Google trước khi hoàn tất.",
  timeout: "Phiên Google đã hết hạn. Vui lòng thử lại.",
  blocked: "Trình duyệt đã chặn cửa sổ Google. Hãy cho phép cửa sổ bật lên cho trang này rồi thử lại.",
  network: "Không kết nối được máy chủ. Vui lòng thử lại sau.",
  "no-session": "Google đã xác nhận nhưng chưa lấy được phiên đăng nhập. Vui lòng thử lại.",
};

export function googleErrorMessage(code: GoogleErrorCode): string {
  return CODE_MESSAGES[code];
}

export function flowFailureMessage(failure: FlowFailure): string {
  return FAILURE_MESSAGES[failure];
}

const LINK_GENERIC = "Không bắt đầu được việc liên kết Google. Vui lòng thử lại sau.";

/** Failure of POST /auth/google/link/begin (password check before the Google popup opens). */
export function describeLinkBeginError(error: unknown): string {
  if (!(error instanceof ApiError)) return LINK_GENERIC;
  if (["NETWORK_ERROR", "REQUEST_TIMEOUT"].includes(error.code)) return FAILURE_MESSAGES.network;
  if (error.status === 403 && error.code === "REAUTH_FAILED") return "Mật khẩu không đúng.";
  if (error.status === 403) return "Tài khoản của bạn không thể thực hiện thao tác này.";
  if (error.status === 401) return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (error.status === 400) return "Mật khẩu chưa hợp lệ.";
  if (error.status === 503) return "Liên kết Google hiện chưa sẵn sàng. Vui lòng thử lại sau.";
  return LINK_GENERIC;
}

/**
 * What to tell the user about a finished popup flow. Null means success: nothing to report here,
 * the caller goes on to fetch the session or reload the identities.
 */
export function describeOutcome(outcome: FlowOutcome): string | null {
  if (outcome.status === "success") return null;
  if (outcome.status === "error") return googleErrorMessage(outcome.code);
  return flowFailureMessage(outcome.reason);
}
