"use client";

import { createContext, useContext, useEffect, useRef, type RefObject } from "react";
import { DEFAULT_LOCALE, LOCALE_COOKIE, LOCALE_COOKIE_MAX_AGE, type Locale } from "./config";
import { MESSAGES, type Messages } from "./messages";

const LocaleContext = createContext<Locale>(DEFAULT_LOCALE);

/**
 * Given the locale the server picked, so the first client render matches the server HTML.
 * Only the locale crosses to the client: dictionaries hold functions and are bundled instead.
 */
export function LocaleProvider({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  return <LocaleContext.Provider value={locale}>{children}</LocaleContext.Provider>;
}

export function useLocale(): Locale {
  return useContext(LocaleContext);
}

export function useMessages(): Messages {
  return MESSAGES[useContext(LocaleContext)];
}

/**
 * The current dictionary for code that runs outside render, such as a data-loading effect: reading
 * it there does not make the effect run again (and reload the data) when the language changes.
 */
export function useMessagesRef(): RefObject<Messages> {
  const messages = useMessages();
  const ref = useRef(messages);
  useEffect(() => {
    ref.current = messages;
  }, [messages]);
  return ref;
}

/** Remember the choice; the caller refreshes so server components render in it too. */
export function saveLocale(locale: Locale): void {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE}; samesite=lax`;
  document.documentElement.lang = locale;
}
