import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

const here = (p: string) => fileURLToPath(new URL(p, import.meta.url));

export default defineConfig({
  root: here("."),
  base: "./",
  publicDir: here("./public"),
  plugins: [react()],
  resolve: { alias: { "grok/canvas": here("../src/grokCanvasShim.ts") } },
  build: { outDir: here("../release-package"), emptyOutDir: true, modulePreload: { polyfill: false } },
});
