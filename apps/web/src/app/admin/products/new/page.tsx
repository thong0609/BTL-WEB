"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getAdminToken } from "@/lib/auth/admin-token";
import { ApiError } from "@/lib/api-client";
import {
  Category,
  ProductInput,
  ProductStatus,
  createAdminProduct,
  fetchAdminCategories,
  generateSlug,
  isValidPriceString,
  isValidSlug,
} from "@/lib/catalog";
import { COMMON_SPEC_KEYS } from "@/lib/specs";
import { useMessages } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";

export default function CreateProductPage() {
  const m = useMessages();
  const a = m.admin;
  const f = a.productForm;
  const n = a.newProduct;
  const router = useRouter();

  const [categories, setCategories] = useState<Category[]>([]);
  const [loadingCats, setLoadingCats] = useState(true);

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [sku, setSku] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [priceAmount, setPriceAmount] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<ProductStatus>("DRAFT");
  const [featured, setFeatured] = useState(false);
  const [specs, setSpecs] = useState<{ key: string; value: string }[]>([{ key: "", value: "" }]);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getAdminToken()
      .then((token) => fetchAdminCategories(token, 1, 100, controller.signal))
      .then((res) => {
        if (!controller.signal.aborted) {
          setCategories(res.items);
          if (res.items.length > 0) {
            setCategoryId(res.items[0].id);
          }
          setLoadingCats(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoadingCats(false);
      });
    return () => controller.abort();
  }, []);

  const handleNameChange = (val: string) => {
    setName(val);
    if (!slug || slug === generateSlug(name)) {
      setSlug(generateSlug(val));
    }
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

    const trimmedName = name.trim();
    const trimmedSlug = slug.trim();
    const trimmedSku = sku.trim();
    const trimmedPrice = priceAmount.trim();

    if (!trimmedName) return setError(f.nameRequired);
    if (!trimmedSku) return setError(f.skuRequired);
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
      const payload: ProductInput = {
        name: trimmedName,
        slug: trimmedSlug,
        sku: trimmedSku,
        categoryId,
        priceAmount: String(Number.parseInt(trimmedPrice, 10)),
        currency: "VND",
        description: description.trim(),
        status,
        isFeatured: featured,
        specifications: specificationsObj,
      };

      const created = await createAdminProduct(payload, await getAdminToken());
      router.push(`/admin/products/${created.id}`);
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setError(adminErrorText(err, err.status === 409 ? n.conflict : n.failed, m));
      } else {
        setError(n.failed);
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
            href="/admin/products"
            className="text-xs font-semibold text-neutral-600 hover:text-black underline"
          >
            {n.back}
          </Link>
          <h1 className="text-2xl font-bold tracking-tight mt-2">{n.title}</h1>
          <p className="text-sm text-neutral-600 mt-0.5">
            {n.lead}
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="p-4 mb-6 bg-white border-2 border-black text-black rounded text-sm font-medium"
          >
            {a.common.error(error)}
          </div>
        )}

        <form
          onSubmit={handleSubmit}
          className="bg-white p-6 rounded border border-neutral-300 space-y-6"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label htmlFor="prod-name" className="block text-xs font-semibold mb-1">
                {f.name}
              </label>
              <input
                id="prod-name"
                type="text"
                maxLength={200}
                placeholder={n.namePlaceholder}
                value={name}
                onChange={(e) => handleNameChange(e.target.value)}
                required
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="prod-sku" className="block text-xs font-semibold mb-1">
                {f.sku}
              </label>
              <input
                id="prod-sku"
                type="text"
                maxLength={64}
                placeholder="KB-NUPHY-A75-01"
                value={sku}
                onChange={(e) => setSku(e.target.value)}
                required
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none font-mono"
              />
            </div>

            <div>
              <label htmlFor="prod-slug" className="block text-xs font-semibold mb-1">
                Slug URL *
              </label>
              <input
                id="prod-slug"
                type="text"
                maxLength={180}
                placeholder="ban-phim-co-nuphy-air75-v2"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                required
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none font-mono"
              />
            </div>

            <div>
              <label htmlFor="prod-cat" className="block text-xs font-semibold mb-1">
                {f.category}
              </label>
              {loadingCats ? (
                <div className="text-xs text-neutral-500 py-2">{n.loadingCategories}</div>
              ) : categories.length === 0 ? (
                <div className="text-xs text-black py-2">
                  {n.noCategories}{" "}
                  <Link href="/admin/categories" className="underline font-bold">
                    {n.createCategory}
                  </Link>
                </div>
              ) : (
                <select
                  id="prod-cat"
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
              )}
            </div>

            <div>
              <label htmlFor="prod-price" className="block text-xs font-semibold mb-1">
                {f.price}
              </label>
              <input
                id="prod-price"
                type="number"
                min="0"
                step="1"
                placeholder="2450000"
                value={priceAmount}
                onChange={(e) => setPriceAmount(e.target.value)}
                required
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none font-mono"
              />
            </div>

            <div>
              <label htmlFor="prod-status" className="block text-xs font-semibold mb-1">
                {f.status}
              </label>
              <select
                id="prod-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as ProductStatus)}
                className="w-full border border-neutral-400 rounded px-3 py-2 text-sm focus:border-black focus:outline-none bg-white"
              >
                <option value="DRAFT">{n.draftDefault}</option>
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
            <label htmlFor="prod-desc" className="block text-xs font-semibold mb-1">
              {f.description}
            </label>
            <textarea
              id="prod-desc"
              rows={4}
              placeholder={n.descriptionPlaceholder}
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
                    placeholder={n.specNamePlaceholder}
                    list="spec-keys"
                    value={item.key}
                    onChange={(e) => handleSpecChange(idx, "key", e.target.value)}
                    className="w-1/3 border border-neutral-400 rounded px-3 py-1.5 text-xs focus:border-black focus:outline-none"
                  />
                  <input
                    type="text"
                    placeholder={n.specValuePlaceholder}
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
              href="/admin/products"
              className="px-4 py-2 border border-neutral-400 rounded text-sm hover:bg-neutral-100"
            >
              {a.common.cancel}
            </Link>
            <button
              type="submit"
              disabled={submitting}
              className="px-6 py-2 bg-black text-white rounded text-sm font-semibold hover:bg-neutral-800 disabled:opacity-50"
            >
              {submitting ? n.submitting : n.submit}
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
