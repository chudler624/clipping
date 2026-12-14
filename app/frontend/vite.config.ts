import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Dev: the UI runs on 5173 and proxies to the local API; production: `npm run build`, FastAPI serves dist/ on 127.0.0.1:8765.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": "http://127.0.0.1:8765", "/media": "http://127.0.0.1:8765", "/auth": "http://127.0.0.1:8765" } },
  build: { outDir: "dist", sourcemap: false },
});
