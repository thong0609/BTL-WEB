import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).auth.forgot.title };
}

export default function ForgotPasswordPage() {
  return <ForgotPasswordForm />;
}
