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

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <nav aria-label="Đường dẫn" className="text-sm text-slate-500">
        <Link href="/" className="hover:text-teal-700">Trang chủ</Link>
        <span className="mx-2">/</span>
        <Link href="/products" className="hover:text-teal-700">Sản phẩm</Link>
        {category && (
          <>
            <span className="mx-2">/</span>
            <Link href={`/products?category=${category.id}`} className="hover:text-teal-700">{category.name}</Link>
          </>
        )}
      </nav>

      {loading ? (
        <div className="mt-6 grid gap-10 md:grid-cols-2" aria-hidden="true">
          <div className="aspect-square animate-pulse rounded-3xl bg-slate-100" />
          <div className="space-y-4">
            <div className="h-8 w-3/4 animate-pulse rounded bg-slate-100" />
            <div className="h-10 w-1/3 animate-pulse rounded bg-slate-100" />
            <div className="h-24 animate-pulse rounded bg-slate-100" />
          </div>
        </div>
      ) : error || !product ? (
        <div className="mx-auto mt-10 max-w-lg rounded-2xl border border-slate-200 bg-white p-10 text-center">
          <h1 className="text-lg font-semibold text-slate-900">Không tìm thấy sản phẩm</h1>
          <p className="mt-2 text-sm text-slate-500">{error || "Sản phẩm không tồn tại hoặc đã ngừng kinh doanh."}</p>
          <Link href="/products" className="mt-6 inline-block rounded-full bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-800">Xem sản phẩm khác</Link>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-10 md:grid-cols-2">
            <div>
              <div className="aspect-square overflow-hidden rounded-3xl border border-slate-200 bg-white">
                <ProductVisual image={image} name={product.name} category={category?.slug} size={640} priority />
              </div>
              {product.images.length > 1 && (
                <div className="mt-4 flex gap-3 overflow-x-auto pb-1">
                  {product.images.map((img, idx) => (
                    <button
                      key={img.id}
                      type="button"
                      aria-label={`Xem ảnh ${idx + 1}`}
                      onClick={() => setActiveImageIdx(idx)}
                      className={`h-20 w-20 shrink-0 overflow-hidden rounded-xl border-2 ${idx === activeImageIdx ? "border-teal-600" : "border-transparent opacity-70 hover:opacity-100"}`}
                    >
                      <Image src={img.url} alt={img.altText || `Ảnh ${idx + 1}`} width={80} height={80} unoptimized className="h-full w-full object-cover" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              {category && <p className="text-sm font-medium text-teal-700">{category.name}</p>}
              <h1 className="mt-1 text-3xl font-bold tracking-tight text-slate-900">{product.name}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-3 text-sm text-slate-500">
                <AvailabilityBadge value={product.availability} />
                <span>Mã sản phẩm: {product.sku}</span>
              </div>
              <p className="mt-6 text-4xl font-extrabold tracking-tight text-slate-900">{formatVND(product.priceAmount)}</p>

              <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-5">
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

              <ul className="mt-6 space-y-2 text-sm text-slate-600">
                <li>✓ Thanh toán khi nhận hàng (COD)</li>
                <li>✓ Phí giao hàng đồng giá, hiển thị trước khi đặt</li>
                <li>✓ Theo dõi trạng thái đơn trong mục “Đơn của tôi”</li>
              </ul>
            </div>
          </div>

          <div className="mt-12 grid gap-8 lg:grid-cols-[1fr_380px]">
            <section className="rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="text-lg font-semibold text-slate-900">Mô tả sản phẩm</h2>
              <p className="mt-3 whitespace-pre-line text-sm leading-7 text-slate-700">{product.description || "Chưa có mô tả chi tiết."}</p>
            </section>
            {specs.length > 0 && (
              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="text-lg font-semibold text-slate-900">Thông số kỹ thuật</h2>
                <dl className="mt-3 divide-y divide-slate-100 text-sm">
                  {specs.map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-4 py-2.5">
                      <dt className="text-slate-500">{k}</dt>
                      <dd className="text-right font-medium text-slate-900">{v}</dd>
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
