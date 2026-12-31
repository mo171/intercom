import type { DocPageProps } from "../doc-page";
import type { Doc, DocGroup, DocIndexGroup, DocLink } from "../types";
import { install, linking, platforms, troubleshooting } from "./connect";
import { architecture, why } from "./inside";
import { introduction, quickstart } from "./start";
import { agent, customize, inbox, knowledgeBase, plans, team } from "./use";

/** Every page, in reading order. */
const docGroups: DocGroup[] = [
  { title: "Start here", docs: [introduction, quickstart] },
  {
    title: "Connect your website",
    docs: [install, platforms, linking, troubleshooting],
  },
  {
    title: "Use MovinDesk",
    docs: [knowledgeBase, agent, inbox, customize, team, plans],
  },
  { title: "Under the hood", docs: [architecture, why] },
];

const docHref = (doc: Doc) => (doc.slug ? `/docs/${doc.slug}` : "/docs");

const toLink = (doc: Doc): DocLink => ({
  title: doc.title,
  description: doc.description,
  href: docHref(doc),
});

export const allDocs: Doc[] = docGroups.flatMap((group) => group.docs);

export const docIndex: DocIndexGroup[] = docGroups.map((group) => ({
  title: group.title,
  links: group.docs.map((doc) => ({
    ...toLink(doc),
    headings: doc.sections
      .flatMap((section) => [section, ...(section.sections ?? [])])
      .map(({ id, title }) => ({ id, title })),
  })),
}));

export function findDoc(slug: string[] | undefined): DocPageProps | undefined {
  const index = allDocs.findIndex((doc) => doc.slug === (slug ?? []).join("/"));
  const doc = allDocs[index];
  const group = docGroups.find((g) => doc && g.docs.includes(doc));
  if (!doc || !group) return undefined;
  const previous = allDocs[index - 1];
  const next = allDocs[index + 1];
  return {
    doc,
    group: group.title,
    previous: previous && toLink(previous),
    next: next && toLink(next),
  };
}
