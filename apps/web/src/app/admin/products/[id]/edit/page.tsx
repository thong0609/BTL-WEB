"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getAdminToken } from "@/lib/auth/admin-token";
import { ApiError } from "@/lib/api-client";
import {
  Category,
  ProductPatch,
  ProductStatus,
  fetchAdminCategories,
  fetchAdminProductDetail,
  isValidPriceString,
  isValidSlug,
  patchAdminProduct,
  formatVND,
  pricePreview,
} from "@/lib/catalog";
import { PriceTag } from "@/components/shop/price-tag";
import { COMMON_SPEC_KEYS } from "@/lib/specs";
import { useLocale, useMessages, useMessagesRef } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";

export default function EditProductPage() {
  const m = useMessages();
  const latest = useMessagesRef();
  const a = m.admin;
  const f = a.productForm;
  const ed = a.editProduct;
  const params = useParams();
  const router = useRouter();
  const id = params?.id as string;

  const [categories, setCategories] = useState<Category[]>([]);
  const [reloadTick, setReloadTick] = useState(0);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflictOccurred, setConflictOccurred] = useState(false);

  const [currentVersion, setCurrentVersion] = useState<number>(0);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [sku, setSku] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [priceAmount, setPriceAmount] = useState("");
  const [savedPrice, setSavedPrice] = useState("");
  const [recentLowest, setRecentLowest] = useState<string | null>(null);
  const locale = useLocale();
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<ProductStatus>("DRAFT");
  const [featured, setFeatured] = useState(false);
  const [specs, setSpecs] = useState<{ key: string; value: string }[]>([{ key: "", value: "" }]);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    getAdminToken()
      .then((token) => Promise.all([
      fetchAdminProductDetail(id, token, controller.signal),
      fetchAdminCategories(token, 1, 100, controller.signal).catch(() => ({ items: [] })),
    ]))
      .then(([prod, catRes]) => {
        if (!controller.signal.aborted) {
          setCategories(catRes.items);
          setCurrentVersion(prod.version);
          setName(prod.name);
          setSlug(prod.slug);
          setSku(prod.sku);
          setCategoryId(prod.categoryId);
          setPriceAmount(prod.priceAmount);
          setSavedPrice(prod.priceAmount);
          setRecentLowest(prod.recentLowestPriceAmount ?? null);
          setDescription(prod.description || "");
          setStatus(prod.status);
          setFeatured(prod.isFeatured === true);
          if (prod.specifications && Object.keys(prod.specifications).length > 0) {
            setSpecs(
              Object.entries(prod.specifications).map(([key, value]) => ({ key, value }))
            );
          } else {
            setSpecs([{ key: "", value: "" }]);
          }
          setError(null);
          setConflictOccurred(false);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(adminErrorText(err, latest.current.admin.editProduct.loadFailed, latest.current));
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [id, reloadTick, latest]);

  const handleReloadAfterConflict = () => {
    setLoading(true);
    setConflictOccurred(false);
    setError(null);
    setReloadTick((prev) => prev + 1);
  };

  const handleAddSpec = () => {
    setSpecs((prev) => [...prev, { key: "", value: "" }]);
  };

  const handleRemoveSpec = (index: number) => {
    setSpecs((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSpecChange = (index: number, field: "key" | "value", val: string) => {
    setSpecs((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], [field]: val };
      return next;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setConflictOccurred(false);

    const trimmedName = name.trim();
    const trimmedSlug = slug.trim();
    const trimmedPrice = priceAmount.trim();

    if (!trimmedName) return setError(f.nameRequired);
    if (!isValidSlug(trimmedSlug)) {
      return setError(a.common.slugInvalid);
    }
    if (!categoryId) return setError(f.categoryRequired);
    if (!isValidPriceString(trimmedPrice)) {
      return setError(f.priceInvalid);
    }

    const specificationsObj: Record<string, string> = {};
    for (const item of specs) {
      if (item.key.trim() && item.value.trim()) {
        specificationsObj[item.key.trim()] = item.value.trim();
      }
    }

    setSubmitting(true);
    try {
      const patch: ProductPatch = {
        expectedVersion: currentVersion,
        name: trimmedName,
        slug: trimmedSlug,
        categoryId,
        priceAmount: String(Number.parseInt(trimmedPrice, 10)),
        currency: "VND",
        description: description.trim(),
        status,
        isFeatured: featured,
        specifications: specificationsObj,
      };

      await patchAdminProduct(id, patch, await getAdminToken());
      router.push(`/admin/products/${id}`);
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          setConflictOccurred(true);
          setError(adminErrorText(err, ed.conflict, m));
        } else {
          setError(adminErrorText(err, ed.failed, m));
        }
      } else {
        setError(ed.failed);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-neutral-50 text-black">

      <main className="max-w-4xl mx-auto px-4 sm:px-6 py-8">
        <div className="mb-6">
          <Link
            href={`/admin/products/${id}`}
            className="text-xs font-semibold text-neutral-600 hover:text-black underline"
          >
            {ed.back}
          </Link>
          <h1 className="text-2xl font-bold tracking-tight mt-2">{ed.title}</h1>
          <p className="text-sm text-neutral-600 mt-0.5">
            {ed.version}{" "}
            <code className="font-mono bg-neutral-200 px-1.5 py-0.5 rounded text-xs font-bold">
              {currentVersion}
            </code>
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="p-4 mb-6 bg-white border-2 border-black text-black rounded text-sm space-y-2"
          >
            <p className="font-semibold">{a.common.error(error)}</p>
            {conflictOccurred && (
              <button
                type="button"
                onClick={handleReloadAfterConflict}
                className="px-3 py-1.5 bg-black text-white rounded text-xs font-semibold hover:bg-neutral-800"
              >
                {ed.reloadLatest}
              </button>
            )}
          </div>
        )}

        {loading ? (
          <div className="py-20 text-center text-neutral-600 font-medium text-sm">
            {ed.loading}
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            className="bg-white p-6 rounded border border-neutral-300 space-y-6"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label htmlFor="edit-name" className="block text-xs font-semibold mb-1">
                  {f.name}
                </label>
                <input
                  id="edit-name"
                  type="text"
                  maxLength={200}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="edit-sku" className="block text-xs font-semibold mb-1">
                  {ed.skuFixed}
                </label>
                <input
                  id="edit-sku"
                  type="text"
                  value={sku}
                  disabled
                  className="w-full border border-neutral-300 bg-neutral-100 text-neutral-600 rounded px-3 py-2 text-sm font-mono cursor-not-allowed"
                />
              </div>

              <div>
                <label htmlFor="edit-slug" className="block text-xs font-semibold mb-1">
                  Slug URL *
                </label>
                <input
                  id="edit-slug"
                  type="text"
                  maxLength={180}
                  value={slug}
                  onChange={(e) => setSlug(e.target.value)}
                  required
                  className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none font-mono"
                />
              </div>

              <div>
                <label htmlFor="edit-cat" className="block text-xs font-semibold mb-1">
                  {f.category}
                </label>
                <select
                  id="edit-cat"
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none bg-white"
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="edit-price" className="block text-xs font-semibold mb-1">
                  {f.price}
                </label>
                <input
                  id="edit-price"
                  type="number"
                  min="0"
                  step="1"
                  value={priceAmount}
                  onChange={(e) => setPriceAmount(e.target.value)}
                  required
                  className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none font-mono"
                />
                <PricePreviewNote
                  preview={pricePreview(priceAmount, savedPrice, recentLowest)}
                  price={priceAmount.trim()}
                  locale={locale}
                />
              </div>

              <div>
                <label htmlFor="edit-status" className="block text-xs font-semibold mb-1">
                  {f.status}
                </label>
                <select
                  id="edit-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as ProductStatus)}
                  className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none bg-white"
                >
                  <option value="DRAFT">{f.statuses.DRAFT}</option>
                  <option value="ACTIVE">{f.statuses.ACTIVE}</option>
                  <option value="DISCONTINUED">{f.statuses.DISCONTINUED}</option>
                </select>
              </div>
              <label className="flex items-start gap-2 text-sm sm:col-span-2">
                <input type="checkbox" checked={featured} onChange={(e) => setFeatured(e.target.checked)} className="mt-1" />
                <span><span className="font-semibold">{f.featured}</span> <span className="block text-xs text-neutral-600">{f.featuredHint}</span></span>
              </label>
            </div>

            <div>
              <label htmlFor="edit-desc" className="block text-xs font-semibold mb-1">
                {f.description}
              </label>
              <textarea
                id="edit-desc"
                rows={4}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none"
              />
            </div>

            <div className="pt-2 border-t border-neutral-200">
              <div className="flex justify-between items-center mb-2">
                <span className="block text-xs font-semibold">{f.specs}</span>
                <button
                  type="button"
                  onClick={handleAddSpec}
                  className="text-xs font-semibold text-black hover:underline"
                >
                  {f.addSpec}
                </button>
              </div>

              <p className="mb-2 text-xs text-neutral-600">{f.specHint}</p>
              <datalist id="spec-keys">{COMMON_SPEC_KEYS.map((k) => <option key={k} value={k} />)}</datalist>
              <div className="space-y-2">
                {specs.map((item, idx) => (
                  <div key={idx} className="flex items-center space-x-2">
                    <input
                      type="text"
                      placeholder={f.specName}
                      list="spec-keys"
                      value={item.key}
                      onChange={(e) => handleSpecChange(idx, "key", e.target.value)}
                      className="w-1/3 border border-neutral-400 rounded px-3 py-1.5 text-xs focus:border-black focus:outline-none"
                    />
                    <input
                      type="text"
                      placeholder={f.specValue}
                      value={item.value}
                      onChange={(e) => handleSpecChange(idx, "value", e.target.value)}
                      className="flex-1 border border-neutral-400 rounded px-3 py-1.5 text-xs focus:border-black focus:outline-none"
                    />
                    {specs.length > 1 && (
                      <button
                        type="button"
                        onClick={() => handleRemoveSpec(idx)}
                        className="px-2 py-1 text-xs text-neutral-700 hover:text-black underline"
                      >
                        {a.common.remove}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="flex justify-end space-x-3 pt-4 border-t border-neutral-200">
              <Link
                href={`/admin/products/${id}`}
                className="px-4 py-2 border border-neutral-400 rounded text-sm hover:bg-neutral-100"
              >
                {a.common.cancel}
              </Link>
              <button
                type="submit"
                disabled={submitting}
                className="px-6 py-2 bg-black text-white rounded text-sm font-semibold hover:bg-neutral-800 disabled:opacity-50"
              >
                {submitting ? a.common.saving : ed.submit}
              </button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}

/** Under the price field: whether the storefront will show a reduction, and why not. */
function PricePreviewNote({
  preview,
  price,
  locale,
}: {
  preview: ReturnType<typeof pricePreview>;
  price: string;
  locale: ReturnType<typeof useLocale>;
}) {
  const m = useMessages();
  const p = m.admin.pricePreview;
  if (preview === null || preview.kind === "unchanged") {
    return <p className="mt-1 text-xs text-neutral-500">{p.rule}</p>;
  }
  if (preview.kind === "sale") {
    return (
      <p role="status" className="mt-1 text-xs text-neutral-600">
        {p.willShow} <PriceTag price={price} compareAt={preview.was} size="sm" />
      </p>
    );
  }
  return (
    <p role="status" className="mt-1 text-xs text-neutral-600">
      {preview.kind === "none" ? p.noSale(formatVND(preview.lowest, locale)) : p.noHistory}
    </p>
  );
}
