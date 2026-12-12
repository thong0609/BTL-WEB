import { Suspense } from "react";
import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { LoginForm } from "@/components/auth/login-form";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).auth.login.title };
}

// The form reads ?next= on the client, so it sits inside a Suspense boundary.
export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
