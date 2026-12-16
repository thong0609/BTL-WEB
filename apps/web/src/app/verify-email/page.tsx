import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { VerifyEmailView } from "@/components/auth/verify-email-view";

// The token is in the URL fragment, which browsers never send. no-referrer is a second guard,
// and noindex keeps the page out of search results.
export async function generateMetadata(): Promise<Metadata> {
  return {
    title: (await getMessages()).verifyEmail.title,
    referrer: "no-referrer",
    robots: { index: false, follow: false },
  };
}

export default function VerifyEmailPage() {
  return <VerifyEmailView />;
}
