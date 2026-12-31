import type { ReactNode } from "react";

/** A string is a paragraph, with `code`, **bold** and [links](/docs) inside. */
export type DocBlock = ReactNode;

export type DocSubsection = {
  id: string;
  title: string;
  body: DocBlock[];
};

export type DocSection = DocSubsection & { sections?: DocSubsection[] };

export type Doc = {
  /** Path after /docs. Empty for the introduction. */
  slug: string;
  title: string;
  description: string;
  /** Shown before the first heading. */
  intro?: DocBlock[];
  sections: DocSection[];
};

export type DocGroup = { title: string; docs: Doc[] };

/** What the navigation and search need, without the pages' content. */
export type DocLink = { title: string; description: string; href: string };

export type DocIndexGroup = {
  title: string;
  links: (DocLink & { headings: { id: string; title: string }[] })[];
};

export type TocItem = { id: string; title: string; nested: boolean };
