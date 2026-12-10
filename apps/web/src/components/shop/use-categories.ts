"use client";

import { useEffect, useState } from "react";
import { fetchCategories, type Category } from "@/lib/catalog";

/** Visible categories for navigation; an empty list while loading or when Catalog is down. */
export function useCategories(): Category[] {
  const [categories, setCategories] = useState<Category[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    fetchCategories(1, 50, controller.signal)
      .then((page) => { if (!controller.signal.aborted) setCategories(page.items); })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return categories;
}
