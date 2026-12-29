// The app's router, built from the generated route tree.
import { createRouter } from "@tanstack/react-router";
import { routeTree } from "./routeTree.gen";

/** Build the router TanStack Start uses on the client and while prerendering. */
export function getRouter() {
  // Off: it writes scroll positions, keyed by page, to sessionStorage (LEGAL 3.2, owner decision Q6 in T6.4).
  return createRouter({ routeTree, scrollRestoration: false });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof getRouter>;
  }
}
