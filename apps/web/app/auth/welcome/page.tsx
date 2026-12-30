import type { Metadata } from "next";
import { WelcomeForm } from "@/components/auth/welcome-form";
import { requireViewer } from "@/lib/auth/viewer";
import { getKindeSession } from "@/lib/kinde/session";

export const metadata: Metadata = { title: "Name your business" };

export default async function WelcomePage() {
  await requireViewer(["needs-workspace"]);
  const session = await getKindeSession();
  return <WelcomeForm email={session?.email ?? null} />;
}
