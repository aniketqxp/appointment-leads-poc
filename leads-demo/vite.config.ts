import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

// "grok/canvas" is the Grok Bot page runtime module; locally it is a thin re-export of React.
// web/demo_page.tsx stays the single source of truth and is imported from the parent folder.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "grok/canvas": fileURLToPath(new URL("./src/grokCanvasShim.ts", import.meta.url)) } },
  server: { fs: { allow: [".."] } },
});
