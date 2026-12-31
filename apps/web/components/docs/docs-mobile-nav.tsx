"use client";

import { MenuIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { navLinks } from "@/components/landing/content";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { DocsNav } from "./docs-nav";
import { siteHref } from "./site-href";
import type { DocIndexGroup } from "./types";

export function DocsMobileNav({
  groups,
}: {
  groups: readonly DocIndexGroup[];
}) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        render={
          <Button
            variant="ghost"
            size="icon-lg"
            aria-label="Open menu"
            className="-ml-2 lg:hidden"
          />
        }
      >
        <MenuIcon />
      </SheetTrigger>
      <SheetContent side="left" className="gap-0 overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Docs</SheetTitle>
        </SheetHeader>
        <div className="flex flex-col gap-4 px-2 pb-8">
          <DocsNav groups={groups} onNavigate={close} />
          <Separator />
          <div className="flex flex-col items-start">
            {navLinks.map((link) => (
              <Button
                key={link.href}
                variant="ghost"
                size="lg"
                nativeButton={false}
                render={<Link href={siteHref(link.href)} onClick={close} />}
              >
                {link.label}
              </Button>
            ))}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
