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
      <p className="rounded-lg bg-slate-50 p-3 text-sm font-medium text-slate-600" role="status">
        {unavailableReason}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-slate-700">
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
            className="mt-1 block h-12 w-24 rounded-xl border border-slate-300 px-3 text-base font-normal focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
          />
        </label>
        <button
          type="button"
          onClick={add}
          className="h-12 flex-1 rounded-xl border-2 border-teal-700 px-5 text-sm font-semibold text-teal-800 hover:bg-teal-50"
        >
          Thêm vào giỏ
        </button>
        <button
          type="button"
          onClick={() => {
            if (add()) router.push("/checkout");
          }}
          className="h-12 flex-1 rounded-xl bg-teal-700 px-5 text-sm font-semibold text-white shadow-sm hover:bg-teal-800"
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
