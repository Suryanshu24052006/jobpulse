import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // In development Vite forwards API calls. In Docker, Nginx does this job.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
