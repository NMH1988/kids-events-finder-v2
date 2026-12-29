// Vite build of the web app: TanStack Start in SPA mode, with `/` prerendered to static HTML.
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import viteReact from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [
    tanstackStart({
      // Static files only (no Node server in production): every other path gets the SPA shell.
      spa: { enabled: true, maskPath: "/?spa-shell" },
      pages: [{ path: "/", prerender: { enabled: true, crawlLinks: false, outputPath: "/index.html" } }],
      prerender: { failOnError: true },
    }),
    // React's plugin must come after TanStack Start's.
    viteReact(),
  ],
  build: {
    // No source maps in the public build.
    sourcemap: false,
  },
});
