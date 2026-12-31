"use client";

import { useSuspenseQuery } from "@tanstack/react-query";
import {
  BookOpenIcon,
  CreditCardIcon,
  HouseIcon,
  InboxIcon,
  type LucideIcon,
  UsersIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ComponentProps, useState } from "react";
import { LinkPendingIcon } from "@/components/link-pending";
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";
import {
  allowedSections,
  type DashboardSectionKey,
} from "@/lib/dashboard-sections";
import { isInboxPath, moveInInbox } from "@/lib/inbox/navigation";
import { orpc } from "@/lib/orpc/client";
import { routes } from "@/lib/routes";

const icons: Record<DashboardSectionKey, LucideIcon> = {
  home: HouseIcon,
  knowledge: BookOpenIcon,
  inbox: InboxIcon,
  billing: CreditCardIcon,
  team: UsersIcon,
};

/** Loads the whole section while the pointer is on its way to the click. */
function SectionLink({
  href,
  ...props
}: ComponentProps<typeof Link> & { href: string }) {
  const [wanted, setWanted] = useState(false);
  return (
    <Link
      {...props}
      href={href}
      prefetch={wanted ? true : null}
      onPointerEnter={(event) => {
        props.onPointerEnter?.(event);
        setWanted(true);
      }}
      onFocus={(event) => {
        props.onFocus?.(event);
        setWanted(true);
      }}
      onNavigate={(event) => {
        // The inbox is already on screen: this only closes the conversation.
        if (href !== routes.inbox || !isInboxPath(window.location.pathname)) {
          return;
        }
        event.preventDefault();
        moveInInbox(href);
      }}
    />
  );
}

/** Only the sections the member's permissions open (PRD T-5). */
export function NavMain() {
  const pathname = usePathname();
  const { permissions } = useSuspenseQuery(
    orpc.member.getCurrent.queryOptions(),
  ).data;
  const items = allowedSections(permissions);

  return (
    <SidebarGroup>
      <SidebarGroupContent>
        <SidebarMenu className="gap-1.5">
          {items.map((item) => {
            const active = item.matches(pathname);
            const Icon = icons[item.key];
            return (
              <SidebarMenuItem key={item.href}>
                <SidebarMenuButton
                  tooltip={item.title}
                  isActive={active}
                  className="h-10 gap-3 px-3 text-sm group-data-[collapsible=icon]:size-11! group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:gap-0 group-data-[collapsible=icon]:px-0! data-active:bg-brand/10 [&_svg]:size-5 data-active:[&_svg]:text-brand group-data-[collapsible=icon]:[&>span:last-child]:sr-only"
                  render={
                    <SectionLink
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                    />
                  }
                >
                  <LinkPendingIcon>
                    <Icon />
                  </LinkPendingIcon>
                  <span>{item.title}</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}
