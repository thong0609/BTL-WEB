import { OrderList } from "@/components/order-list";

export default function AdminOrdersPage() {
  return <main className="page-main"><h1 className="page-title">Quản lý đơn hàng</h1><OrderList admin /></main>;
}
