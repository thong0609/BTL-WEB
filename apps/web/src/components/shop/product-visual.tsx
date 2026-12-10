import Image from "next/image";
import type { ProductImageItem } from "@/lib/catalog";
import { categoryKind as kindOf, type CategoryKind as Kind } from "@/lib/site";

const TINTS: Record<Kind, string> = {
  mouse: "from-sky-50 to-sky-100 text-sky-700",
  keyboard: "from-violet-50 to-violet-100 text-violet-700",
  headphones: "from-rose-50 to-rose-100 text-rose-700",
  monitor: "from-emerald-50 to-emerald-100 text-emerald-700",
  storage: "from-amber-50 to-amber-100 text-amber-700",
  laptop: "from-teal-50 to-teal-100 text-teal-700",
  box: "from-slate-50 to-slate-100 text-slate-500",
};

function Icon({ kind, className }: { kind: Kind; className?: string }) {
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.4, strokeLinecap: "round", strokeLinejoin: "round" } as const;
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      {kind === "mouse" && <g {...common}><rect x="15" y="6" width="18" height="34" rx="9" /><path d="M24 6v11M15 17h18" /></g>}
      {kind === "keyboard" && <g {...common}><rect x="4" y="13" width="40" height="22" rx="3" /><path d="M10 19h2M16 19h2M22 19h2M28 19h2M34 19h4M10 24h2M16 24h2M22 24h2M28 24h2M34 24h4M14 29h20" /></g>}
      {kind === "headphones" && <g {...common}><path d="M8 30v-6a16 16 0 0 1 32 0v6" /><rect x="6" y="28" width="8" height="12" rx="3" /><rect x="34" y="28" width="8" height="12" rx="3" /></g>}
      {kind === "monitor" && <g {...common}><rect x="5" y="8" width="38" height="25" rx="2.5" /><path d="M18 41h12M24 33v8" /></g>}
      {kind === "storage" && <g {...common}><rect x="9" y="6" width="30" height="36" rx="3" /><circle cx="24" cy="21" r="8" /><circle cx="24" cy="21" r="1.5" /><path d="M14 36h4" /></g>}
      {kind === "laptop" && <g {...common}><rect x="10" y="10" width="28" height="19" rx="2" /><path d="M5 35h38l-3 4H8z" /></g>}
      {kind === "box" && <g {...common}><path d="M24 5 41 14v20L24 43 7 34V14z" /><path d="M7 14l17 9 17-9M24 23v20" /></g>}
    </svg>
  );
}

/** The first product image, or a tidy category illustration when the product has none yet. */
export function ProductVisual({
  image,
  name,
  category,
  size = 480,
  priority = false,
  className = "",
}: {
  image?: ProductImageItem;
  name: string;
  category?: string;
  size?: number;
  priority?: boolean;
  className?: string;
}) {
  if (image) {
    return (
      <Image
        src={image.url}
        alt={image.altText || name}
        width={size}
        height={size}
        unoptimized
        priority={priority}
        className={`h-full w-full object-cover ${className}`}
      />
    );
  }
  const kind = kindOf(category);
  return (
    <div className={`flex h-full w-full items-center justify-center bg-gradient-to-br ${TINTS[kind]} ${className}`}>
      <Icon kind={kind} className="h-1/3 w-1/3 opacity-80" />
      <span className="sr-only">{name}</span>
    </div>
  );
}

export function CategoryIcon({ category, className, iconClassName = "h-7 w-7" }: { category: string; className?: string; iconClassName?: string }) {
  const kind = kindOf(category);
  return (
    <span className={`inline-flex items-center justify-center rounded-2xl bg-gradient-to-br ${TINTS[kind]} ${className ?? ""}`}>
      <Icon kind={kind} className={iconClassName} />
    </span>
  );
}
