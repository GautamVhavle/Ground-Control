/**
 * Vite configuration.
 * Uses the React plugin (Oxc-based) and Tailwind CSS v4 plugin.
 */
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const repoName = process.env.GITHUB_REPOSITORY?.split("/")[1];

// https://vite.dev/config/
export default defineConfig({
  // Served from the site root locally and for a custom domain; under the repo path on GitHub Pages.
  base: process.env.VITE_BASE ?? (repoName ? `/${repoName}/` : "/"),
  plugins: [react(), tailwindcss()],
  build: {
    target: ["es2020", "chrome87", "safari14", "firefox78"],
  },
});
