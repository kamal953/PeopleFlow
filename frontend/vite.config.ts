import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Read VITE_API_URL from the repository-root .env (shared with the backend).
  envDir: "..",
  server: { port: 5173, strictPort: true },
});
