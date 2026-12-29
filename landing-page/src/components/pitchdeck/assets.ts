import { assetUrl } from "../../lib/constants";

/**
 * Resolves a public asset path against the configured Vite base URL.
 *
 * @param file - File name inside the `public/` directory.
 * @returns Base-aware URL safe for GitHub Pages sub-path deployments.
 */
export function asset(file: string): string {
  return assetUrl(file);
}
