import type { FlowEnv } from "./google-flow";

// The only place the Google flow touches `window`. Kept thin on purpose: every rule lives in
// google-flow.ts and is tested there with a fake environment.

const POPUP_FEATURES = "popup,width=500,height=700";

export function browserFlowEnv(): FlowEnv {
  return {
    open() {
      // No "noopener": the callback page answers through window.opener. Opened blank and sent to
      // Google afterwards, so the window opens inside the click and is not taken for an ad.
      const popup = window.open("about:blank", "_blank", POPUP_FEATURES);
      if (popup === null) return null;
      return {
        source: popup,
        get closed() {
          return popup.closed;
        },
        navigate(url) {
          popup.location.href = url;
        },
        close() {
          popup.close();
        },
      };
    },
    origin: window.location.origin,
    onMessage(handler) {
      const listener = (event: MessageEvent) => handler({ origin: event.origin, source: event.source, data: event.data });
      window.addEventListener("message", listener);
      return () => window.removeEventListener("message", listener);
    },
    onChannel(name, handler) {
      // Some browsers have no BroadcastChannel; postMessage is still there.
      if (typeof BroadcastChannel === "undefined") return () => undefined;
      const channel = new BroadcastChannel(name);
      channel.onmessage = (event: MessageEvent) => handler(event.data);
      return () => channel.close();
    },
    setTimeout: (task, ms) => window.setTimeout(task, ms),
    clearTimeout: (handle) => window.clearTimeout(handle as number),
  };
}
