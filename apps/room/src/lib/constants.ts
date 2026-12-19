import type { BrandId } from "@resana/ui/brand";

export const PRODUCT = "sohbat" as const;
export const BRAND_ID: BrandId = "sohbat";
/** Per-link browser state: the session token after joining and this browser's device id. */
export const DEVICE_KEY = "sohbat.device";
export const sessionKey = (token: string) => `sohbat.session.${token}`;
