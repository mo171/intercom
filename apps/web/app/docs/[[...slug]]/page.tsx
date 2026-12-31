import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { allDocs, findDoc } from "@/components/docs/content";
import { DocPage } from "@/components/docs/doc-page";

export const dynamicParams = false;

export function generateStaticParams() {
  return allDocs.map((doc) => ({ slug: doc.slug ? doc.slug.split("/") : [] }));
}

export async function generateMetadata({
  params,
}: PageProps<"/docs/[[...slug]]">): Promise<Metadata> {
  const found = findDoc((await params).slug);
  if (!found) return {};
  return {
    title: `${found.doc.title} | MovinDesk docs`,
    description: found.doc.description,
  };
}

export default async function Page({ params }: PageProps<"/docs/[[...slug]]">) {
  const found = findDoc((await params).slug);
  if (!found) notFound();
  return <DocPage {...found} />;
}
