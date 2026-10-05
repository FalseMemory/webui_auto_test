import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// 后端端口：优先取环境变量 BACKEND_PORT（verify.py 自动启动前端时会注入），
// 其次取 .env 中的 VITE_BACKEND_PORT，最后回落到默认 8002。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, new URL(".", import.meta.url).pathname, "");
  const backendPort = process.env.BACKEND_PORT || env.VITE_BACKEND_PORT || "8002";
  const backendTarget = `http://127.0.0.1:${backendPort}`;

  return {
    plugins: [react(), tailwindcss()],
    server: {
      host: "0.0.0.0",
      port: 5173,
      proxy: {
        "/api": { target: backendTarget, changeOrigin: true },
        "/health": { target: backendTarget, changeOrigin: true },
      },
    },
  };
});
