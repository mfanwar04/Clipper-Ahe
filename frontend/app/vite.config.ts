import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Hasil build masuk ke backend agar laptop tim tidak perlu Node: server FastAPI menyajikannya di "/".
// `npm run dev` (port 5173) meneruskan /api ke server `clipper serve` (port 8765).
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: "../../backend/clipper/server/static",
    emptyOutDir: true,
    chunkSizeWarningLimit: 800,
  },
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
});
