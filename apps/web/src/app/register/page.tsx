import { Suspense } from "react";
import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { RegisterForm } from "@/components/auth/register-form";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).auth.register.title };
}

export default function RegisterPage() {
  return (
    <Suspense fallback={null}>
      <RegisterForm />
    </Suspense>
  );
}
