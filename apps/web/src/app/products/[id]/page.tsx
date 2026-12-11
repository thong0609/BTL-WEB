"use client";

import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AddToCart } from "@/components/add-to-cart";
import { AvailabilityBadge } from "@/components/shop/product-card";
import { ProductVisual } from "@/components/shop/product-visual";
import { ApiError } from "@/lib/api-client";
import {
  Category,
  Product,
  fetchCategories,
  fetchProductDetail,
  formatVND,
} from "@/lib/catalog";

export default function ProductDetailPage() {
  const params = useParams();
  const id = params?.id as string;

  const [product, setProduct] = useState<Product | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [activeImageIdx, setActiveImageIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    Promise.all([
      fetchProductDetail(id, controller.signal),
      fetchCategories(1, 100, controller.signal).catch(() => ({ items: [] })),
    ])
      .then(([prod, catRes]) => {
        if (!controller.signal.aborted) {
          setProduct(prod);
          setCategories(catRes.items);
          setActiveImageIdx(0);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof ApiError ? err.message : "Không thể tải thông tin sản phẩm.");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [id]);

  const category = categories.find((c) => c.id === product?.categoryId);

  const image = product?.images?.[activeImageIdx] ?? product?.images?.[0];
  const specs = product ? Object.entries(product.specifications ?? {}) : [];

  const crumb = "hover:text-cobalt";

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <nav aria-label="Đường dẫn" className="text-sm text-muted">
        <Link href="/" className={crumb}>Trang chủ</Link>
        <span aria-hidden="true" className="mx-2">/</span>
        <Link href="/products" className={crumb}>Sản phẩm</Link>
        {category && (
          <>
            <span aria-hidden="true" className="mx-2">/</span>
            <Link href={`/products?category=${category.id}`} className={crumb}>{category.name}</Link>
          </>
        )}
      </nav>

      {loading ? (
        <div className="mt-6 grid gap-10 md:grid-cols-[7fr_5fr]" aria-hidden="true">
          <div className="aspect-square animate-pulse rounded-2xl bg-plate" />
          <div className="space-y-4">
            <div className="h-9 w-3/4 animate-pulse rounded bg-plate" />
            <div className="h-10 w-1/3 animate-pulse rounded bg-plate" />
            <div className="h-28 animate-pulse rounded bg-plate" />
          </div>
        </div>
      ) : error || !product ? (
        <div className="mx-auto mt-12 max-w-lg rounded-[10px] border border-rule bg-white p-10 text-center">
          <h1 className="text-2xl font-bold text-ink">Không tìm thấy sản phẩm</h1>
          <p className="mt-2 text-sm text-ink-soft">{error || "Sản phẩm không tồn tại hoặc đã ngừng kinh doanh."}</p>
          <Link href="/products" className="btn-primary mt-6">Xem sản phẩm khác</Link>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-10 md:grid-cols-[7fr_5fr] lg:gap-14">
            <div>
              <div className="aspect-square overflow-hidden rounded-2xl bg-plate">
                <ProductVisual image={image} name={product.name} category={category?.slug} size={720} priority />
              </div>
              {product.images.length > 1 && (
                <div className="mt-3 flex gap-3 overflow-x-auto pb-1">
                  {product.images.map((img, idx) => (
                    <button
                      key={img.id}
                      type="button"
                      aria-label={`Xem ảnh ${idx + 1}`}
                      aria-pressed={idx === activeImageIdx}
                      onClick={() => setActiveImageIdx(idx)}
                      className={`h-20 w-20 shrink-0 overflow-hidden rounded-lg border-2 bg-plate ${idx === activeImageIdx ? "border-ink" : "border-transparent opacity-70 hover:opacity-100"}`}
                    >
                      <Image src={img.url} alt={img.altText || `Ảnh ${idx + 1}`} width={80} height={80} unoptimized className="h-full w-full object-cover" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="md:pt-2">
              <h1 className="text-balance text-3xl font-bold text-ink sm:text-4xl">{product.name}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                <AvailabilityBadge value={product.availability} />
                <span>Mã {product.sku}</span>
              </div>
              <p className="mt-6 font-display text-4xl font-bold tabular-nums text-ink">{formatVND(product.priceAmount)}</p>

              <div className="mt-8 border-t border-rule pt-6">
                <AddToCart
                  productId={product.id}
                  unavailableReason={
                    product.status !== "ACTIVE"
                      ? "Sản phẩm này hiện không mở bán."
                      : product.availability === "OUT_OF_STOCK"
                        ? "Sản phẩm tạm hết hàng."
                        : null
                  }
                />
              </div>

              <dl className="mt-8 grid gap-4 rounded-[10px] bg-white p-5 text-sm ring-1 ring-rule sm:grid-cols-2">
                <div>
                  <dt className="font-semibold text-ink">Trả tiền khi nhận hàng</dt>
                  <dd className="mt-1 text-ink-soft">Kiểm tra hàng trước khi thanh toán.</dd>
                </div>
                <div>
                  <dt className="font-semibold text-ink">Phí giao đồng giá</dt>
                  <dd className="mt-1 text-ink-soft">Hiện rõ trước khi bạn đặt.</dd>
                </div>
              </dl>
            </div>
          </div>

          <div className="mt-16 grid gap-12 border-t border-rule pt-10 lg:grid-cols-[7fr_5fr] lg:gap-14">
            <section>
              <h2 className="text-2xl font-bold text-ink">Mô tả</h2>
              <p className="mt-4 max-w-prose whitespace-pre-line leading-7 text-ink-soft">{product.description || "Cửa hàng chưa thêm mô tả cho sản phẩm này."}</p>
            </section>
            {specs.length > 0 && (
              <section>
                <h2 className="text-2xl font-bold text-ink">Thông số</h2>
                <dl className="mt-4 divide-y divide-rule border-y border-rule text-sm">
                  {specs.map(([k, v]) => (
                    <div key={k} className="grid grid-cols-[2fr_3fr] gap-4 py-3">
                      <dt className="text-muted">{k}</dt>
                      <dd className="font-medium text-ink">{v}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}
          </div>
        </>
      )}
    </main>
  );
}
