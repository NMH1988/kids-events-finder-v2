// The app's router, built from the generated route tree.
import { createRouter } from "@tanstack/react-router";
import { routeTree } from "./routeTree.gen";

/** Build the router TanStack Start uses on the client and while prerendering. */
export function getRouter() {
  return createRouter({ routeTree, scrollRestoration: true });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof getRouter>;
  }
}
