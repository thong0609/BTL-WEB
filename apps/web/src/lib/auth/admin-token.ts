/**
 * The signed-in user's access token for code that cannot use React context, such as the
 * Catalog admin pages' API helpers. The token comes from the one session of the tab
 * (AuthProvider): admins no longer paste a JWT by hand, and logging out ends access here too.
 */
type TokenSource = () => Promise<string | null>;

let source: TokenSource | null = null;
let markReady: () => void = () => {};
let ready = new Promise<void>((resolve) => { markReady = resolve; });

/** Called by AuthProvider. Returns a function that unregisters this source. */
export function setAccessTokenSource(next: TokenSource): () => void {
  source = next;
  markReady();
  return () => {
    if (source !== next) return;
    source = null;
    ready = new Promise<void>((resolve) => { markReady = resolve; });
  };
}

/**
 * The current access token, refreshed when it is about to expire; "" when nobody is signed in.
 * Child effects run before the provider's, so this waits briefly for the provider to register.
 */
export async function getAdminToken(waitMs = 5_000): Promise<string> {
  if (source === null) {
    await Promise.race([ready, new Promise((resolve) => setTimeout(resolve, waitMs))]);
  }
  const current = source;
  if (current === null) return "";
  try {
    return (await current()) ?? "";
  } catch {
    return "";
  }
}
