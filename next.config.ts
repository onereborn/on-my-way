import type { NextConfig } from "next";

// Where the Python backend is. "npm run dev" uses the one on your PC, and the
// live website uses the one online. Set BACKEND_URL to use a different one.
const backend =
  process.env.BACKEND_URL ||
  (process.env.NODE_ENV === "production"
    ? "https://on-my-way.deployxa.online"
    : "http://127.0.0.1:8000");

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Send /api requests to the Python backend.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
