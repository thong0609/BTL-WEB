import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";

// The token is in the URL fragment, which browsers never send. no-referrer is a second guard,
// and noindex keeps the page out of search results.
export async function generateMetadata(): Promise<Metadata> {
  return {
    title: (await getMessages()).auth.reset.title,
    referrer: "no-referrer",
    robots: { index: false, follow: false },
  };
}

export default function ResetPasswordPage() {
  return <ResetPasswordForm />;
}
