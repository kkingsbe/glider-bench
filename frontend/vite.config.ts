import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { ProxyOptions } from "vite";
import { defineConfig } from "vitest/config";

const target = process.env.MC_API_URL ?? "http://127.0.0.1:8770";

/**
 * The Python server rejects requests whose Origin is not http://<Host> (DNS-rebinding guard).
 * Through the dev proxy the browser's Origin is the Vite origin, so rewrite it to the target's.
 * /api/run/<id>/stream is Server-Sent Events; http-proxy pipes it through without buffering.
 */
const proxy: ProxyOptions = {
  target,
  changeOrigin: true,
  configure: (p) => {
    const origin = new URL(target).origin;
    p.on("proxyReq", (proxyReq) => {
      if (proxyReq.getHeader("origin") !== undefined) proxyReq.setHeader("origin", origin);
    });
  },
};

export default defineConfig(({ command }) => ({
  // The Python server serves the build under /static/ (index.html itself at /).
  base: command === "build" ? "/static/" : "/",
  plugins: [
    react(),
    {
      name: "gliderbench-brochure",
      apply: "build",
      generateBundle() {
        // Only the public brochure belongs in the wheel and the app image.
        const files = [
          "index.html",
          "style.css",
          "app.js",
          "data.js",
          "cost_data.js",
          "img/mc-runs.png",
        ];
        for (const file of files) {
          this.emitFile({
            type: "asset",
            fileName: `brochure/${file}`,
            source: readFileSync(resolve(import.meta.dirname, "../landing", file)),
          });
        }
      },
    },
  ],
  build: {
    outDir: "../src/gliderbench/mission_control/static",
    emptyOutDir: true,
    license: { fileName: "licenses.md" },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": proxy, "/brochure": proxy },
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
}));
