// Locale routing (next-intl) for the room; there is no sign-in: a link is the candidate's key.
import type { NextRequest } from "next/server";
import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";
import { keepInternal } from "./lib/keep-internal";

const intl = createMiddleware(routing);

export default function proxy(request: NextRequest) {
  return keepInternal(intl(request), request);
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
