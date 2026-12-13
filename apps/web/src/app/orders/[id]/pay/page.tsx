import { OrderPayOs } from "@/components/order-payos";

type Props = { params: Promise<{ id: string }> };

export default async function OrderPayPage({ params }: Props) {
  const { id } = await params;
  return (
    <main className="order-page">
      <OrderPayOs id={id} />
    </main>
  );
}