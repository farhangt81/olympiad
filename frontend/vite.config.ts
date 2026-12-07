import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  build: { manifest: "manifest.json", rollupOptions: { input: "src/main.tsx" } },
});
