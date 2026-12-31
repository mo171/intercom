"use client";

import { FileTextIcon, HashIcon, SearchIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Kbd } from "@/components/ui/kbd";
import type { DocIndexGroup } from "./types";

export function DocsSearch({ groups }: { groups: readonly DocIndexGroup[] }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k") return;
      if (!event.metaKey && !event.ctrlKey) return;
      event.preventDefault();
      setOpen((current) => !current);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  return (
    <>
      <Button
        variant="secondary"
        size="lg"
        onClick={() => setOpen(true)}
        className="justify-start font-normal text-muted-foreground max-sm:size-9 max-sm:justify-center max-sm:bg-transparent max-sm:px-0 sm:w-56 lg:w-64"
      >
        <SearchIcon data-icon="inline-start" />
        <span className="max-sm:sr-only">Search the docs</span>
        <Kbd className="ml-auto hidden bg-background sm:inline-flex">
          Ctrl K
        </Kbd>
      </Button>
      <CommandDialog
        open={open}
        onOpenChange={setOpen}
        title="Search the docs"
        description="Find a page or a section."
        className="sm:max-w-lg"
      >
        <Command>
          <CommandInput placeholder="Search the docs" />
          <CommandList className="max-h-96">
            <CommandEmpty>Nothing found. Try another word.</CommandEmpty>
            {groups.map((group) => (
              <CommandGroup key={group.title} heading={group.title}>
                {group.links.map((link) => (
                  <Fragment key={link.href}>
                    <CommandItem
                      value={`${link.title} ${link.href}`}
                      keywords={[link.description]}
                      onSelect={() => go(link.href)}
                    >
                      <FileTextIcon />
                      {link.title}
                    </CommandItem>
                    {link.headings.map((heading) => (
                      <CommandItem
                        key={heading.id}
                        value={`${link.title} ${heading.title} ${link.href}#${heading.id}`}
                        onSelect={() => go(`${link.href}#${heading.id}`)}
                        className="pl-6 text-muted-foreground"
                      >
                        <HashIcon />
                        {heading.title}
                      </CommandItem>
                    ))}
                  </Fragment>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  );
}
