/** The landing page's own links, made to work from any page. */
export function siteHref(href: string): string {
  return href.startsWith("#") ? `/${href}` : href;
}
