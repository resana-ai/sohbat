import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/**
 * Cookie names carry the product id: Core sets resana_session, resana_csrf and resana_locale, and
 * cookies ignore ports, so a product cookie with a Core name would overwrite Core's.
 */
/** httpOnly cookie with the access token from "Sign in with Resana" (never readable by JS). */
export const SESSION_COOKIE = "sohbat_session";
/** httpOnly cookie with the refresh token (rotating), used only by /api/auth/refresh. */
export const REFRESH_COOKIE = "sohbat_refresh";
/** How often the session was renewed in the last half minute (path /api/auth); stops a circle of redirects. */
export const RENEWALS_COOKIE = "sohbat_renewals";
/** The active organisation, sent to the API as X-Resana-Org. */
export const ORG_COOKIE = "sohbat_org";
/** Short-lived state of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "sohbat_oidc";

export const PRODUCT = "sohbat" as const;

/** The product's brand art id; the unrendered template falls back to the Resana mark. */
const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
