import { routes } from "@/lib/routes";

const AUTH_API_PATH = "/api/auth";

export const kindeRoutes = {
  login: `${AUTH_API_PATH}/login`,
  register: `${AUTH_API_PATH}/register`,
  logout: `${AUTH_API_PATH}/logout`,
} as const;

/** Signs in again, into the given organization, then opens the dashboard. */
export function signInToOrganizationUrl(orgCode: string): string {
  const params = new URLSearchParams({
    org_code: orgCode,
    post_login_redirect_url: routes.dashboard,
  });
  return `${kindeRoutes.login}?${params}`;
}

/** Where to go after signing in. Only dashboard pages, so a link can't send people elsewhere. */
export function safeReturnTo(value: unknown): string {
  if (typeof value !== "string") return routes.dashboard;
  const isDashboardPage =
    value === routes.dashboard ||
    value.startsWith(`${routes.dashboard}/`) ||
    value.startsWith(`${routes.dashboard}?`);
  return isDashboardPage ? value : routes.dashboard;
}

/**
 * Hands an email from our own form to Kinde, which skips its email screen and
 * asks for the code. Without a connection ID, Kinde shows its email screen.
 *
 * Signing in uses the register route too: it signs in people who have an
 * account, while the login route stops new people at Kinde's own email form.
 */
export function emailAuthUrl(options: {
  email: string;
  connectionId: string | null;
  returnTo: string;
}): string {
  const params = new URLSearchParams({
    login_hint: options.email,
    post_login_redirect_url: options.returnTo,
  });
  if (options.connectionId) params.set("connection_id", options.connectionId);
  return `${kindeRoutes.register}?${params}`;
}

/** Opens a social connection, such as Google, without showing a Kinde screen. */
export function socialAuthUrl(options: {
  connectionId: string;
  returnTo: string;
}): string {
  const params = new URLSearchParams({
    connection_id: options.connectionId,
    post_login_redirect_url: options.returnTo,
  });
  return `${kindeRoutes.register}?${params}`;
}
