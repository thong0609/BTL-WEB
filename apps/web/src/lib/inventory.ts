import { adminErrorText } from "@/i18n/errors";
import type { Messages } from "@/i18n/messages";
import { ApiError } from "./api-client";

export type Stock = {
  productId: string;
  onHandQuantity: number;
  reservedQuantity: number;
  availableQuantity: number;
  lowStockThreshold: number;
  version: number;
};
export type ProductLabel = {
  productId: string;
  name: string;
  sku: string;
  category: string;
};
export type Movement = {
  id: string;
  operationId: string;
  productId: string;
  movementType: string;
  onHandDelta: number;
  reservedDelta: number;
  onHandAfter: number;
  reservedAfter: number;
  reason: string;
  createdAt: string;
};
export type Page<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};
export type StockCreate = { productId: string; lowStockThreshold: number };
export type StockAdjustment = {
  productId: string;
  delta: number;
  reason: string;
  expectedVersion: number;
};
export type InventoryQuery = {
  page: number;
  pageSize: number;
  lowStock?: boolean;
};
export type InventoryApi = {
  list(query: InventoryQuery, signal?: AbortSignal): Promise<Page<Stock>>;
  movements(
    productId: string,
    page: number,
    signal?: AbortSignal,
  ): Promise<Page<Movement>>;
  initialize(body: StockCreate, key: string): Promise<Stock>;
  adjust(body: StockAdjustment, key: string): Promise<Stock>;
};

export const MAX_INTEGER = 2_147_483_647;
export const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function stockResponse(value: Stock): Stock {
  const quantities = [
    value.onHandQuantity,
    value.reservedQuantity,
    value.availableQuantity,
    value.lowStockThreshold,
    value.version,
  ];
  if (
    !UUID_PATTERN.test(value.productId) ||
    quantities.some((n) => !Number.isInteger(n) || n < 0 || n > MAX_INTEGER) ||
    value.onHandQuantity - value.reservedQuantity !== value.availableQuantity
  ) {
    throw new ApiError(
      "Inventory data is not valid",
      "INVALID_RESPONSE",
      502,
    );
  }
  return value;
}

/** The site's signed-in request (bearer token, one refresh on 401), as `useAuth().authorizedRequest`. */
export type AuthorizedRequest = <T>(path: string, init?: Omit<RequestInit, "signal"> & { signal?: AbortSignal }) => Promise<T>;

export function createInventoryApi(send: AuthorizedRequest): InventoryApi {
  const root = "/admin/inventory";
  async function write(
    path: string,
    body: StockCreate | StockAdjustment,
    key: string,
  ) {
    return stockResponse(
      await send<Stock>(root + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": key,
        },
        body: JSON.stringify(body),
      }),
    );
  }
  return {
    async list(query, signal) {
      const params = new URLSearchParams({
        page: String(query.page),
        pageSize: String(query.pageSize),
      });
      if (query.lowStock !== undefined)
        params.set("lowStock", String(query.lowStock));
      const result = await send<Page<Stock>>(`${root}?${params}`, { signal });
      return { ...result, items: result.items.map(stockResponse) };
    },
    movements(productId, page, signal) {
      if (!UUID_PATTERN.test(productId)) throw new Error("Invalid product ID");
      return send<Page<Movement>>(
        `${root}/${productId}/movements?page=${page}&pageSize=10`,
        { signal },
      );
    },
    initialize: (body, key) => write("/items", body, key),
    adjust: (body, key) => write("/adjustments", body, key),
  };
}

type InventoryCode = Exclude<keyof Messages["inventory"]["errors"], "generic" | "loginUnavailable" | "requestId">;
const INVENTORY_CODES: readonly InventoryCode[] = [
  "STOCK_VERSION_CONFLICT", "STOCK_CONFIGURATION_CONFLICT", "INSUFFICIENT_STOCK", "STOCK_LIMIT_EXCEEDED",
  "IDEMPOTENCY_CONFLICT", "NOT_FOUND", "AUTH_INVALID", "SESSION_EXPIRED", "FORBIDDEN", "DEPENDENCY_UNAVAILABLE",
  "INVALID_PRODUCT_ID",
];
const isInventoryCode = (code: string): code is InventoryCode => (INVENTORY_CODES as readonly string[]).includes(code);

export function inventoryError(error: unknown, m: Messages): string {
  const t = m.inventory.errors;
  if (!(error instanceof ApiError)) return t.generic;
  if (error.status === 404 && error.code === "HTTP_ERROR") return t.loginUnavailable;
  if (isInventoryCode(error.code)) return t[error.code];
  return adminErrorText(error, t.generic, m);
}

export function unknownOutcome(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 0 || error.status >= 500)
  );
}

// A form owns one attempt. Ambiguous network failures must retry the same body/key.
export class InventoryAttempt {
  readonly key: string;
  constructor(
    readonly body: StockCreate | StockAdjustment,
    key = crypto.randomUUID(),
  ) {
    this.key = key;
  }
}
