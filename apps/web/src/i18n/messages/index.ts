import type { Locale } from "../config";
import { en } from "./en";
import { vi, type Messages } from "./vi";

export type { Messages };

/** Both dictionaries are bundled: they are small, and switching then needs no extra request. */
export const MESSAGES: Record<Locale, Messages> = { vi, en };
