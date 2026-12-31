import {
  ArrowDownIcon,
  InfoIcon,
  type LucideIcon,
  TriangleAlertIcon,
} from "lucide-react";
import Link from "next/link";
import { Children, Fragment, type ReactNode } from "react";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  CodeBlock,
  CodeBlockActions,
  CodeBlockContent,
  CodeBlockCopyButton,
  CodeBlockHeader,
  CodeBlockLine,
  CodeBlockTitle,
} from "@/components/ui/code-block";
import {
  Item,
  ItemContent,
  ItemDescription,
  ItemGroup,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { highlightCode } from "@/lib/highlighter";
import { cn } from "@/lib/utils";
import { RichText } from "./rich-text";
import type { DocBlock } from "./types";

const text = "text-[15px]/7 text-pretty text-foreground/85 md:text-base/7";

/** Renders a page's blocks. Strings become paragraphs. */
export function Blocks({ children }: { children: readonly DocBlock[] }) {
  return (
    <div className="flex flex-col gap-5">
      {children.map((block, i) =>
        typeof block === "string" ? (
          <p key={i} className={text}>
            <RichText>{block}</RichText>
          </p>
        ) : (
          <Fragment key={i}>{block}</Fragment>
        ),
      )}
    </div>
  );
}

export function List({ items }: { items: readonly string[] }) {
  return (
    <ul
      className={cn(
        text,
        "flex list-disc flex-col gap-2 pl-5 marker:text-muted-foreground",
      )}
    >
      {items.map((item) => (
        <li key={item} className="pl-1.5">
          <RichText>{item}</RichText>
        </li>
      ))}
    </ul>
  );
}

export function Steps({ children }: { children: ReactNode }) {
  return (
    <ol className="flex flex-col">
      {Children.map(children, (child, i) => (
        <li className="group/step grid grid-cols-[28px_minmax(0,1fr)] gap-x-4 md:gap-x-5">
          <div aria-hidden className="flex flex-col items-center gap-2">
            <Badge
              variant="secondary"
              className="size-7 rounded-full p-0 text-[13px] tabular-nums"
            >
              {i + 1}
            </Badge>
            <span className="w-px flex-1 bg-border group-last/step:hidden" />
          </div>
          <div className="pb-9 group-last/step:pb-0">{child}</div>
        </li>
      ))}
    </ol>
  );
}

export function Step({
  title,
  children,
}: {
  title: string;
  children: readonly DocBlock[];
}) {
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-base/7 font-semibold md:text-[17px]/7">{title}</h3>
      <Blocks>{children}</Blocks>
    </div>
  );
}

export function Note({
  title,
  children,
  tone = "info",
}: {
  title: string;
  children: string;
  tone?: "info" | "warning";
}) {
  return (
    <Alert className="rounded-xl border-transparent bg-muted/60 px-4 py-3.5">
      {tone === "warning" ? <TriangleAlertIcon /> : <InfoIcon />}
      <AlertTitle className="line-clamp-none">{title}</AlertTitle>
      <AlertDescription className="text-[15px]/relaxed">
        <p>
          <RichText>{children}</RichText>
        </p>
      </AlertDescription>
    </Alert>
  );
}

/** The first column is each row's label. */
export function DataTable({
  head,
  rows,
  highlight,
  minWidth,
}: {
  head: readonly string[];
  rows: readonly (readonly string[])[];
  /** Index of a column to emphasize. */
  highlight?: number;
  /** For wide tables, which scroll sideways on small screens. */
  minWidth?: string;
}) {
  return (
    <div className="overflow-hidden rounded-xl ring-1 ring-foreground/10">
      <Table style={{ minWidth }}>
        <TableHeader>
          <TableRow className="bg-muted/50 hover:bg-muted/50">
            {head.map((cell, i) => (
              <TableHead
                key={cell}
                className={cn(
                  "h-auto px-4 py-3 align-bottom whitespace-normal",
                  i === highlight && "bg-muted",
                )}
              >
                {cell}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, rowIndex) => (
            // Labels can repeat or be empty, and rows never move.
            <TableRow key={rowIndex} className="hover:bg-transparent">
              {row.map((cell, i) => (
                <TableCell
                  key={i}
                  className={cn(
                    "px-4 py-3 align-top leading-relaxed whitespace-normal text-foreground/80",
                    i === 0 &&
                      "font-medium text-foreground [&_code]:whitespace-nowrap",
                    i === highlight && "bg-muted/60 text-foreground",
                  )}
                >
                  <RichText>{cell}</RichText>
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** Highlighted on the server, so pages ship no highlighter. */
export async function Snippet({
  code,
  title,
  language = "html",
}: {
  code: string;
  title: string;
  language?: "html" | "tsx" | "javascript" | "bash";
}) {
  const lines = (await highlightCode(code, language)) ?? code.split("\n");
  return (
    <CodeBlock className="rounded-xl border-foreground/10 bg-muted/40">
      <CodeBlockHeader className="border-b border-foreground/10 px-4 py-2.5">
        <CodeBlockTitle className="font-mono text-[13px] font-normal text-muted-foreground">
          {title}
        </CodeBlockTitle>
        <CodeBlockActions>
          <CodeBlockCopyButton value={code} />
        </CodeBlockActions>
      </CodeBlockHeader>
      <CodeBlockContent className="px-4 py-3.5 text-[13px]/6 group-has-data-[slot=code-block-header]/code-block:pt-3.5">
        {lines.map((line, i) => (
          <CodeBlockLine key={i}>{line}</CodeBlockLine>
        ))}
      </CodeBlockContent>
    </CodeBlock>
  );
}

export function LinkCards({
  links,
}: {
  links: readonly { title: string; description: string; href: string }[];
}) {
  return (
    <ul className="grid gap-4 sm:grid-cols-2">
      {links.map((link) => (
        <li key={link.href}>
          <Card className="relative h-full rounded-2xl transition-colors [--card-spacing:--spacing(5)] has-[a:hover]:bg-muted/60 dark:has-[a:hover]:bg-muted">
            <CardHeader>
              <CardTitle className="text-[15px]">
                <Link
                  href={link.href}
                  className="outline-none after:absolute after:inset-0 after:rounded-2xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
                >
                  {link.title}
                </Link>
              </CardTitle>
              <CardDescription className="text-[15px]/relaxed">
                {link.description}
              </CardDescription>
            </CardHeader>
          </Card>
        </li>
      ))}
    </ul>
  );
}

export function Answers({
  items,
}: {
  items: readonly { question: string; answer: DocBlock[] }[];
}) {
  return (
    <Accordion multiple>
      {items.map((item) => (
        <AccordionItem key={item.question} value={item.question}>
          <AccordionTrigger className="gap-4 py-4 text-[15px] hover:no-underline md:text-base">
            {item.question}
          </AccordionTrigger>
          <AccordionContent className="pb-5">
            <Blocks>{item.answer}</Blocks>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}

export type FlowNode = {
  icon: LucideIcon;
  title: string;
  description: string;
  /** Where this step can stop, shown beside it. */
  exit?: { label: string; description: string };
};

/** A path that runs top to bottom, with the ways out of it on the right. */
export function Flow({
  label,
  nodes,
}: {
  label: string;
  nodes: readonly FlowNode[];
}) {
  const hasExits = nodes.some((node) => node.exit);
  return (
    <ItemGroup
      aria-label={label}
      className="gap-0 rounded-2xl bg-muted/50 p-4 sm:p-6"
    >
      {nodes.map(({ icon: Icon, title, description, exit }, i) => (
        <div
          key={title}
          role="listitem"
          className={cn(
            "grid gap-x-4",
            hasExits && "md:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]",
          )}
        >
          <Item
            variant="outline"
            className="flex-nowrap items-start rounded-xl border-transparent bg-background px-3.5 py-3 ring-1 ring-foreground/10"
          >
            <ItemMedia variant="icon">
              <Icon aria-hidden />
            </ItemMedia>
            <ItemContent>
              <ItemTitle className="line-clamp-none">{title}</ItemTitle>
              <ItemDescription className="line-clamp-none">
                {description}
              </ItemDescription>
            </ItemContent>
          </Item>
          {exit ? (
            <div
              data-exit
              className={cn(
                "flex flex-col gap-1 border-l border-dashed border-foreground/25 pl-4 max-md:mt-3 max-md:mb-1.5 max-md:ml-5 md:self-center",
              )}
            >
              <Badge variant="outline" className="bg-background">
                {exit.label}
              </Badge>
              <p className="text-[13px]/relaxed text-muted-foreground">
                {exit.description}
              </p>
            </div>
          ) : null}
          {i < nodes.length - 1 ? (
            <ArrowDownIcon
              aria-hidden
              className="col-start-1 mx-auto my-1.5 size-4 text-muted-foreground"
            />
          ) : null}
        </div>
      ))}
    </ItemGroup>
  );
}
