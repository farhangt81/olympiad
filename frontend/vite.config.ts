import { defineConfig } from "vite";

export default defineConfig({
  base: "/static/portal/",
  build: { rollupOptions: { input: "portal.html" } },
});
