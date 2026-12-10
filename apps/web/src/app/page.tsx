"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ProductCard, ProductCardSkeleton } from "@/components/shop/product-card";
import { CategoryIcon } from "@/components/shop/product-visual";
import { useCategories } from "@/components/shop/use-categories";
import { fetchProducts, type Product } from "@/lib/catalog";

const PERKS = [
  { title: "Thanh toán khi nhận hàng", text: "Kiểm tra hàng rồi mới trả tiền (COD)." },
  { title: "Phí giao hàng đồng giá", text: "Biết trước tổng tiền ngay khi đặt." },
  { title: "Theo dõi đơn trực tuyến", text: "Xem trạng thái đơn từ lúc đặt tới lúc nhận." },
];

export default function HomePage() {
  const categories = useCategories();
  const [products, setProducts] = useState<Product[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchProducts({ pageSize: 8, sort: "NEWEST" }, controller.signal)
      .then((page) => { if (!controller.signal.aborted) setProducts(page.items); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, []);

  const categoryOf = (id: string) => categories.find((c) => c.id === id);

  return (
    <main>
      <section className="border-b border-slate-200 bg-gradient-to-br from-teal-50 via-white to-sky-50">
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-4 py-14 sm:px-6 md:grid-cols-2 md:py-20">
          <div>
            <p className="inline-flex rounded-full bg-teal-100 px-3 py-1 text-xs font-semibold text-teal-800">Phụ kiện máy tính</p>
            <h1 className="mt-5 text-4xl font-extrabold leading-tight tracking-tight text-slate-900 sm:text-5xl">
              Nâng cấp góc làm việc <span className="text-teal-700">của bạn</span>
            </h1>
            <p className="mt-5 max-w-lg text-base leading-7 text-slate-600">
              Chuột, bàn phím, tai nghe, màn hình và phụ kiện laptop được chọn lọc cho học tập, làm việc và giải trí.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/products" className="rounded-full bg-teal-700 px-6 py-3 text-sm font-semibold text-white shadow-sm hover:bg-teal-800">Mua sắm ngay</Link>
              <a href="#danh-muc" className="rounded-full border border-slate-300 bg-white px-6 py-3 text-sm font-semibold text-slate-800 hover:bg-slate-50">Xem danh mục</a>
            </div>
          </div>
          <div className="hidden grid-cols-3 gap-4 md:grid" aria-hidden="true">
            {["chuot", "ban-phim", "tai-nghe", "man-hinh", "luu-tru", "laptop"].map((kind, index) => (
              <div key={kind} className={`aspect-square overflow-hidden rounded-3xl shadow-sm ring-1 ring-slate-200 ${index % 2 ? "translate-y-6" : ""}`}>
                <CategoryIcon category={kind} className="h-full w-full rounded-3xl" iconClassName="h-14 w-14" />
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <section className="grid gap-4 py-8 sm:grid-cols-3">
          {PERKS.map((perk) => (
            <div key={perk.title} className="rounded-2xl border border-slate-200 bg-white p-5">
              <p className="text-sm font-semibold text-slate-900">{perk.title}</p>
              <p className="mt-1 text-sm text-slate-500">{perk.text}</p>
            </div>
          ))}
        </section>

        {categories.length > 0 && (
          <section id="danh-muc" className="scroll-mt-32 py-8">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">Danh mục nổi bật</h2>
            <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              {categories.map((category) => (
                <Link key={category.id} href={`/products?category=${category.id}`} className="group flex flex-col items-center rounded-2xl border border-slate-200 bg-white p-5 text-center transition hover:border-teal-300 hover:shadow-md">
                  <CategoryIcon category={category.slug} className="h-14 w-14 transition group-hover:scale-105" />
                  <span className="mt-3 text-sm font-semibold text-slate-800">{category.name}</span>
                </Link>
              ))}
            </div>
          </section>
        )}

        <section className="py-8">
          <div className="flex items-end justify-between gap-4">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">Sản phẩm mới</h2>
            <Link href="/products" className="text-sm font-semibold text-teal-700 hover:text-teal-800">Xem tất cả →</Link>
          </div>
          {failed ? (
            <p role="alert" className="mt-6 rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Chưa tải được sản phẩm. Vui lòng thử lại sau.
            </p>
          ) : (
            <div className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4 lg:gap-6">
              {products === null
                ? Array.from({ length: 8 }, (_, i) => <ProductCardSkeleton key={i} />)
                : products.map((product) => {
                    const category = categoryOf(product.categoryId);
                    return <ProductCard key={product.id} product={product} categoryName={category?.name} categorySlug={category?.slug} />;
                  })}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
