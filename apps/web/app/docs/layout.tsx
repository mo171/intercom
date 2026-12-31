import { docIndex } from "@/components/docs/content";
import { DocsHeader } from "@/components/docs/docs-header";
import { DocsNav } from "@/components/docs/docs-nav";
import { PageTransition } from "@/components/page-transition";
import {
  Sidebar,
  SidebarContent,
  SidebarProvider,
} from "@/components/ui/sidebar";

export default function DocsLayout({ children }: LayoutProps<"/docs">) {
  return (
    <PageTransition>
      {/* The provider also covers the header, whose phone menu shows the same nav. */}
      <SidebarProvider
        data-smooth-scroll
        className="flex-col [--sidebar-width:--spacing(60)]"
      >
        <DocsHeader groups={docIndex} />
        <div className="mx-auto flex w-full max-w-[1440px] flex-1 items-start px-4 md:px-6 lg:px-8">
          <Sidebar
            collapsible="none"
            className="sticky top-16 hidden h-[calc(100svh-4rem)] shrink-0 border-r bg-transparent lg:flex"
          >
            <SidebarContent className="-ml-2.5 scroll-fade-y scrollbar-none pt-6 pb-10">
              <DocsNav groups={docIndex} />
            </SidebarContent>
          </Sidebar>
          <div className="min-w-0 flex-1">{children}</div>
        </div>
      </SidebarProvider>
    </PageTransition>
  );
}
