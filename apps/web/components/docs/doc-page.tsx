import { ArrowLeftIcon, ArrowRightIcon } from "lucide-react";
import Link from "next/link";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import {
  Item,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { cn } from "@/lib/utils";
import { Blocks } from "./blocks";
import { DocsToc, DocsTocMenu } from "./docs-toc";
import type { Doc, DocLink, TocItem } from "./types";

export type DocPageProps = {
  doc: Doc;
  group: string;
  previous?: DocLink;
  next?: DocLink;
};

function toc(doc: Doc): TocItem[] {
  return doc.sections.flatMap((section) => [
    { id: section.id, title: section.title, nested: false },
    ...(section.sections ?? []).map(({ id, title }) => ({
      id,
      title,
      nested: true,
    })),
  ]);
}

export function DocPage({ doc, group, previous, next }: DocPageProps) {
  const items = toc(doc);
  return (
    <div className="flex items-start justify-center gap-10 xl:justify-between">
      <main className="mx-auto w-full max-w-[680px] min-w-0 pt-6 pb-20 md:pt-10">
        <article className="flex flex-col gap-10">
          <header className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-4">
              <Breadcrumb>
                <BreadcrumbList>
                  <BreadcrumbItem>{group}</BreadcrumbItem>
                  <BreadcrumbSeparator />
                  <BreadcrumbItem>
                    <BreadcrumbPage>{doc.title}</BreadcrumbPage>
                  </BreadcrumbItem>
                </BreadcrumbList>
              </Breadcrumb>
              <div className="hidden gap-1.5 sm:flex">
                <PagerButton link={previous} direction="previous" />
                <PagerButton link={next} direction="next" />
              </div>
            </div>
            <h1 className="font-display text-[clamp(32px,5vw,44px)] leading-[1.08] tracking-[-0.04em] text-balance">
              {doc.title}
            </h1>
            <p className="text-base/relaxed text-pretty text-muted-foreground md:text-lg/relaxed">
              {doc.description}
            </p>
            <div className="pt-3 xl:hidden">
              <DocsTocMenu items={items} />
            </div>
          </header>

          {doc.intro ? <Blocks>{doc.intro}</Blocks> : null}

          {doc.sections.map((section) => (
            <section
              key={section.id}
              aria-labelledby={section.id}
              className="flex flex-col gap-5"
            >
              <h2
                id={section.id}
                className="scroll-mt-24 text-xl font-semibold tracking-[-0.02em] text-balance md:text-2xl"
              >
                {section.title}
              </h2>
              <Blocks>{section.body}</Blocks>
              {section.sections?.map((sub) => (
                <section
                  key={sub.id}
                  aria-labelledby={sub.id}
                  className="flex flex-col gap-4 pt-4"
                >
                  <h3
                    id={sub.id}
                    className="scroll-mt-24 text-lg font-semibold tracking-[-0.01em]"
                  >
                    {sub.title}
                  </h3>
                  <Blocks>{sub.body}</Blocks>
                </section>
              ))}
            </section>
          ))}
        </article>

        <nav
          aria-label="Previous and next page"
          className="mt-16 grid gap-4 sm:grid-cols-2"
        >
          {previous ? <PagerCard link={previous} direction="previous" /> : null}
          {next ? <PagerCard link={next} direction="next" /> : null}
        </nav>
      </main>

      <aside className="sticky top-16 hidden max-h-[calc(100svh-4rem)] w-56 shrink-0 overflow-y-auto pt-12 pb-10 xl:block">
        <DocsToc key={doc.slug} items={items} />
      </aside>
    </div>
  );
}

function PagerButton({
  link,
  direction,
}: {
  link?: DocLink;
  direction: "previous" | "next";
}) {
  if (!link) return null;
  const Icon = direction === "previous" ? ArrowLeftIcon : ArrowRightIcon;
  return (
    <Button
      variant="secondary"
      size="icon"
      nativeButton={false}
      render={<Link href={link.href} />}
      aria-label={`${direction === "previous" ? "Previous" : "Next"}: ${link.title}`}
    >
      <Icon />
    </Button>
  );
}

function PagerCard({
  link,
  direction,
}: {
  link: DocLink;
  direction: "previous" | "next";
}) {
  const next = direction === "next";
  const Icon = next ? ArrowRightIcon : ArrowLeftIcon;
  return (
    <Item
      variant="outline"
      render={<Link href={link.href} />}
      className={cn(
        "flex-nowrap rounded-xl px-4 py-3.5",
        next && "flex-row-reverse text-right sm:col-start-2",
      )}
    >
      <ItemMedia variant="icon" className="self-center!">
        <Icon aria-hidden />
      </ItemMedia>
      <ItemContent className={cn(next && "items-end")}>
        <ItemDescription className="text-[13px]">
          {next ? "Next" : "Previous"}
        </ItemDescription>
        <ItemTitle>{link.title}</ItemTitle>
      </ItemContent>
    </Item>
  );
}
