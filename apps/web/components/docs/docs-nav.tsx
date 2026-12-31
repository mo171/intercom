"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";
import type { DocIndexGroup } from "./types";

export function DocsNav({
  groups,
  onNavigate,
}: {
  groups: readonly DocIndexGroup[];
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  return (
    <nav aria-label="Documentation" className="flex flex-col gap-4">
      {groups.map((group) => (
        <SidebarGroup key={group.title} className="p-0">
          <SidebarGroupLabel className="px-2.5 text-[13px] text-muted-foreground">
            {group.title}
          </SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu className="gap-0.5">
              {group.links.map((link) => (
                <SidebarMenuItem key={link.href}>
                  <SidebarMenuButton
                    isActive={pathname === link.href}
                    className="h-9 w-fit max-w-full rounded-lg px-2.5 font-medium md:h-8 md:text-[13.5px]"
                    render={
                      <Link
                        href={link.href}
                        onClick={onNavigate}
                        aria-current={
                          pathname === link.href ? "page" : undefined
                        }
                      />
                    }
                  >
                    <span>{link.title}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      ))}
    </nav>
  );
}
