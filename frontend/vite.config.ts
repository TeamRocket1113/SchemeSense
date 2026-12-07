import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The UI calls relative /api URLs; dev and preview servers proxy them to the backend,
// so no profile data ever travels in a URL and no CORS setup is needed.
const target = process.env.API_PROXY_TARGET ?? "http://localhost:8000";
const proxy = { "/api": { target, changeOrigin: true } };

export default defineConfig({
  plugins: [react()],
  server: {
    // Polling keeps hot reload working on Windows bind mounts.
    watch: { usePolling: true },
    proxy,
  },
  preview: { proxy },
  build: {
    target: "es2020",
    rollupOptions: {
      output: {
        manualChunks: {
          react: ["react", "react-dom", "react-router-dom"],
          motion: ["framer-motion"],
          query: ["@tanstack/react-query"],
          i18n: ["i18next", "react-i18next"],
        },
      },
    },
  },
});
