import QRCode from "react-qr-code";

function isVietQrPayload(value: string): boolean {
  return value.startsWith("000201");
}

function isImageSrc(value: string): boolean {
  return value.startsWith("data:") || value.startsWith("http://") || value.startsWith("https://");
}

type PayOsQrProps = {
  value: string;
  alt: string;
  className?: string;
};

/** payOS live trả chuỗi VietQR (EMV); một số stub có thể trả base64 PNG. */
export function PayOsQr({ value, alt, className = "mx-auto max-w-[260px] rounded-lg border border-slate-200" }: PayOsQrProps) {
  if (isVietQrPayload(value)) {
    return (
      <div className={`bg-white p-3 ${className}`}>
        <QRCode value={value} size={240} level="M" />
      </div>
    );
  }
  const src = isImageSrc(value) ? value : `data:image/png;base64,${value}`;
  return <img src={src} alt={alt} className={className} />;
}