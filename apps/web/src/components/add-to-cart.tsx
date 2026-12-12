"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useMessages } from "@/i18n/client";
import { addToCart, maxLineQuantity } from "@/lib/order-intent";

type Props = { productId: string; unavailableReason?: string | null };
type Notice = { kind: "capped" } | { kind: "added"; quantity: number } | { kind: "full" } | { kind: "storage" };

export function AddToCart({ productId, unavailableReason }: Props) {
  const m = useMessages();
  const router = useRouter();
  const [quantity, setQuantity] = useState(1);
  // What happened, not the sentence: it is worded in the current language when shown.
  const [notice, setNotice] = useState<Notice | null>(null);

  function add(): boolean {
    try {
      const result = addToCart(sessionStorage, productId, quantity);
      window.dispatchEvent(new Event("commerce:cart-changed"));
      setNotice(result.capped ? { kind: "capped" } : { kind: "added", quantity: result.quantity });
      return true;
    } catch (error) {
      const full = error instanceof Error && error.message === "CART_FULL";
      setNotice({ kind: full ? "full" : "storage" });
      return false;
    }
  }

  const message =
    notice === null
      ? null
      : notice.kind === "capped"
        ? { tone: "ok" as const, text: m.addToCart.capped(maxLineQuantity) }
        : notice.kind === "added"
          ? { tone: "ok" as const, text: m.addToCart.added(notice.quantity) }
          : { tone: "error" as const, text: notice.kind === "full" ? m.addToCart.cartFull : m.addToCart.storageFailed };

  if (unavailableReason) {
    return (
      <p className="rounded-lg bg-plate p-4 text-sm font-medium text-ink-soft" role="status">
        {unavailableReason}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-ink-soft">
          {m.addToCart.quantity}
          <input
            type="number"
            min={1}
            max={maxLineQuantity}
            value={quantity}
            onChange={(e) => {
              const value = Number(e.target.value);
              if (Number.isInteger(value) && value >= 1 && value <= maxLineQuantity) setQuantity(value);
            }}
            className="field h-12 w-24 py-0 tabular-nums"
          />
        </label>
        <button
          type="button"
          onClick={add}
          className="btn-secondary h-12 flex-1 whitespace-nowrap py-0"
        >
          {m.addToCart.add}
        </button>
        <button
          type="button"
          onClick={() => {
            if (add()) router.push("/checkout");
          }}
          className="btn-primary h-12 flex-1 whitespace-nowrap py-0"
        >
          {m.addToCart.buyNow}
        </button>
      </div>
      {message && (
        <p
          role={message.tone === "ok" ? "status" : "alert"}
          className={`text-sm ${message.tone === "ok" ? "text-ok" : "text-bad"}`}
        >
          {message.text}{" "}
          {message.tone === "ok" && (
            <Link href="/checkout" className="text-link">
              {m.addToCart.viewCart}
            </Link>
          )}
        </p>
      )}
    </div>
  );
}
