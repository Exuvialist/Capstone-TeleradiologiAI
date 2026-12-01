import { NextResponse, type NextRequest } from "next/server";

// Sends visitors to the right place using the "session" and "access_token" cookies set at login (app/login/actions.ts):
// not logged in -> /login (or /daftar); logged in -> only their own role's pages.
export function proxy(request: NextRequest) {
  const value = request.cookies.get("session")?.value;
  const hasToken = Boolean(request.cookies.get("access_token")?.value);
  const role = hasToken && (value === "faskes" || value === "radiologi") ? value : null;
  const { pathname } = request.nextUrl;
  const home = new URL(role ? `/${role}/dashboard` : "/login", request.url);

  if (pathname === "/login" || pathname === "/daftar") return role ? NextResponse.redirect(home) : NextResponse.next();
  if (!role || !pathname.startsWith(`/${role}`)) return NextResponse.redirect(home);
  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/login", "/daftar", "/faskes/:path*", "/radiologi/:path*"],
};
