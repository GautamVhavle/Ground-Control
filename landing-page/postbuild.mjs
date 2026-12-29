// SPA fallbacks for GitHub Pages: direct /pitchdeck and unknown routes serve the app shell.
import { copyFileSync, mkdirSync } from "node:fs";

mkdirSync("dist/pitchdeck", { recursive: true });
copyFileSync("dist/index.html", "dist/pitchdeck/index.html");
copyFileSync("dist/index.html", "dist/404.html");
