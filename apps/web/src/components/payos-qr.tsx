import QRCode from "react-qr-code";

/**
 * payOS returns the VietQR payload (EMV text starting "000201"), not an image: draw it here so
 * the customer can scan it with any banking app.
 */
export function PayOsQr({ value, label }: { value: string; label: string }) {
  if (!value.startsWith("000201")) return null;
  return (
    <figure className="mx-auto w-fit rounded-lg border border-rule bg-white p-3">
      <QRCode value={value} size={240} level="M" title={label} />
    </figure>
  );
}
