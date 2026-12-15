import type { Metadata } from "next";
import { CouponAdmin } from "@/components/admin/coupon-admin";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.coupons.title };
}

export default async function AdminCouponsPage() {
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title mb-2">{m.admin.coupons.title}</h1>
    <p className="mb-8 max-w-3xl text-sm leading-6 text-ink-soft">{m.admin.coupons.lead}</p>
    <CouponAdmin />
  </main>;
}
