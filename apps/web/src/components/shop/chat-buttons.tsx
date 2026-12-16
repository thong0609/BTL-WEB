"use client";

import { useEffect, useId, useState } from "react";
import { useMessages } from "@/i18n/client";
import type { ChatLinks } from "@/lib/chat";

/** A floating "chat with us" button that opens the shop's Zalo and Messenger links (DEC-34). */
export function ChatButtons({ zalo, messenger }: ChatLinks) {
  const t = useMessages().chat;
  const [open, setOpen] = useState(false);
  const menu = useId();
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);
  if (!zalo && !messenger) return null;
  const link = "flex items-center gap-3 rounded-lg px-4 py-3 text-sm font-semibold hover:bg-cobalt-wash";
  return <aside aria-label={t.label} className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-2 print:hidden">
    {open && <nav id={menu} aria-label={t.label} className="panel w-60 p-1 shadow-lg">
      <p className="px-4 pb-1 pt-3 text-xs text-muted">{t.hint}</p>
      {zalo && <a href={zalo} target="_blank" rel="noopener noreferrer" className={link}><span aria-hidden className="grid size-7 place-items-center rounded-full bg-[#0068ff] text-[10px] font-bold text-white">Zalo</span>{t.zalo}</a>}
      {messenger && <a href={messenger} target="_blank" rel="noopener noreferrer" className={link}><span aria-hidden className="grid size-7 place-items-center rounded-full bg-[#0866ff] text-xs font-bold text-white">m</span>{t.messenger}</a>}
    </nav>}
    <button type="button" aria-expanded={open} aria-controls={open ? menu : undefined} onClick={() => setOpen((v) => !v)} className="btn-primary rounded-full px-5 shadow-lg">
      {open ? t.close : t.open}
    </button>
  </aside>;
}
