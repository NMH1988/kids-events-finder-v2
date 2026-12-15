// The public texts, read at build time from packages/meta/meta.json (exported from the API's model).
import meta from "@kof/meta/meta.json";

/** The public texts: AI notice, answer badge and warning, attributions and version. */
export type PublicMeta = typeof meta;

/** The public texts bundled into the build, so the notice shows even when the API is down. */
export const publicMeta: PublicMeta = meta;
