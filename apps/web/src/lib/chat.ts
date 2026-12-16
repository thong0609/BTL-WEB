/**
 * Chat with the shop on Zalo or Messenger (DEC-34): plain links that open the app or site, no
 * third-party script on the page. Read on the server at each render from ZALO_CHAT (the shop's
 * Zalo phone number or Official Account id, digits only) and MESSENGER_PAGE (the Facebook page
 * username). A value of the wrong shape is ignored, so a typo never becomes a link elsewhere.
 */
export type ChatLinks = { zalo: string | null; messenger: string | null };

const ZALO = /^[0-9]{9,20}$/;
const MESSENGER = /^[A-Za-z0-9.]{5,50}$/;

export function chatLinks(env: Record<string, string | undefined> = process.env): ChatLinks {
  const zalo = (env.ZALO_CHAT ?? "").replace(/[\s.-]/g, "");
  const page = (env.MESSENGER_PAGE ?? "").trim();
  return {
    zalo: ZALO.test(zalo) ? `https://zalo.me/${zalo}` : null,
    messenger: MESSENGER.test(page) ? `https://m.me/${page}` : null,
  };
}
