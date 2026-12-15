// The start page of the skeleton: the AI notice, prerendered into the static HTML (LEGAL 4.1).
import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { publicMeta } from "../lib/meta";
import { installTrustedTypesPolicy } from "../lib/trusted-types";

export const Route = createFileRoute("/")({
  component: Home,
});

/** The start page: the app's name, the AI notice and the version. */
function Home() {
  const hydrated = useHydrated();
  return (
    <main>
      <h1>Kids Outing Finder</h1>
      <p className="notice" data-testid="ai-notice">
        {publicMeta.ai_notice}
      </p>
      <p>Version {publicMeta.version}</p>
      {hydrated && (
        <p className="visually-hidden" data-testid="client-ready">
          The page is ready.
        </p>
      )}
    </main>
  );
}

/** Return true once the page has hydrated in the browser, after creating the Trusted Types policy. */
function useHydrated(): boolean {
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => {
    installTrustedTypesPolicy();
    setHydrated(true);
  }, []);
  return hydrated;
}
