import type { Metadata } from "next";
import { EmailAuthForm } from "@/components/auth/email-auth-form";
import { requireViewer } from "@/lib/auth/viewer";
import { safeReturnTo } from "@/lib/kinde/urls";

export const metadata: Metadata = { title: "Sign up" };

export default async function SignUpPage({
  searchParams,
}: PageProps<"/auth/sign-up">) {
  await requireViewer(["signed-out"]);
  const { post_login_redirect_url: returnTo } = await searchParams;
  return (
    <EmailAuthForm
      mode="sign-up"
      emailConnectionId={process.env["KINDE_EMAIL_CONNECTION_ID"] || null}
      googleConnectionId={process.env["KINDE_GOOGLE_CONNECTION_ID"] || null}
      returnTo={safeReturnTo(returnTo)}
    />
  );
}
