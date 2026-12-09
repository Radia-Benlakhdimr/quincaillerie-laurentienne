import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement, /api et /media sont relayés vers FastAPI : même origine,
// donc le témoin httpOnly SameSite=Strict fonctionne sans CORS (voir ADR-0004).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/media": "http://localhost:8000",
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test-setup.js",
  },
});
