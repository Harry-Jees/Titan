import { fileURLToPath } from "node:url";
import { cloudflare } from "@cloudflare/vite-plugin";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), cloudflare()],
  resolve: {
    alias: {
      // The ETHER agent intentionally has no shell/skill-script capability.
      // agents imports this optional peer internally; use a fail-closed stub.
      "just-bash": fileURLToPath(new URL("./src/disabled-just-bash.ts", import.meta.url)),
    },
  },
});
