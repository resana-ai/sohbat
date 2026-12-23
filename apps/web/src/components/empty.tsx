import { EmptyState } from "@resana/ui/empty-state";
import type { ComponentProps } from "react";
import { BRAND_ID } from "@/lib/constants";

/** An empty state in the product's colours. */
export function Empty(
  props: Omit<ComponentProps<typeof EmptyState>, "product" | "art"> & {
    art?: ComponentProps<typeof EmptyState>["art"];
  },
) {
  return <EmptyState art="search" product={BRAND_ID} {...props} />;
}
