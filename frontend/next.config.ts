import type { NextConfig } from "next";

// The browser calls same-origin /api/*; Next.js proxies to the FastAPI backend.
// BACKEND_URL is read at build/start time (Docker: http://backend:8000).
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default nextConfig;
