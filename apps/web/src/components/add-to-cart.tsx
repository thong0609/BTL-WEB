"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { addToCart, maxLineQuantity } from "@/lib/order-intent";

type Props = { productId: string; unavailableReason?: string | null };

export function AddToCart({ productId, unavailableReason }: Props) {
  const router = useRouter();
  const [quantity, setQuantity] = useState(1);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  function add(): boolean {
    try {
      const result = addToCart(sessionStorage, productId, quantity);
      window.dispatchEvent(new Event("commerce:cart-changed"));
      setMessage({
        tone: "ok",
        text: result.capped
          ? `Giỏ hàng đã có tối đa ${maxLineQuantity} sản phẩm này.`
          : `Đã thêm vào giỏ. Trong giỏ: ${result.quantity} sản phẩm này.`,
      });
      return true;
    } catch (error) {
      const full = error instanceof Error && error.message === "CART_FULL";
      setMessage({
        tone: "error",
        text: full
          ? "Giỏ hàng đã đủ 50 loại sản phẩm. Hãy đặt hàng hoặc bớt sản phẩm trước."
          : "Không lưu được giỏ hàng trên trình duyệt.",
      });
      return false;
    }
  }

  if (unavailableReason) {
    return (
      <p className="text-sm font-medium text-neutral-600" role="status">
        {unavailableReason}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs font-bold uppercase tracking-wider text-neutral-900">
          Số lượng
          <input
            type="number"
            min={1}
            max={maxLineQuantity}
            value={quantity}
            onChange={(e) => {
              const value = Number(e.target.value);
              if (Number.isInteger(value) && value >= 1 && value <= maxLineQuantity) setQuantity(value);
            }}
            className="mt-1 block w-24 rounded border border-black px-2 py-1.5 text-sm font-normal"
          />
        </label>
        <button
          type="button"
          onClick={add}
          className="rounded border border-black px-4 py-2 text-sm font-semibold hover:bg-neutral-100"
        >
          Thêm vào giỏ
        </button>
        <button
          type="button"
          onClick={() => {
            if (add()) router.push("/checkout");
          }}
          className="rounded bg-black px-4 py-2 text-sm font-semibold text-white hover:bg-neutral-800"
        >
          Mua ngay
        </button>
      </div>
      {message && (
        <p
          role={message.tone === "ok" ? "status" : "alert"}
          className={`text-sm ${message.tone === "ok" ? "text-emerald-800" : "text-red-700"}`}
        >
          {message.text}{" "}
          {message.tone === "ok" && (
            <Link href="/checkout" className="underline">
              Xem giỏ hàng
            </Link>
          )}
        </p>
      )}
    </div>
  );
}
