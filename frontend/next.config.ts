import type { NextConfig } from "next";

// Browser API calls stay same-origin so the HTTP-only session cookie works
// across Vercel (frontend) and Render (backend) without cross-site cookie issues.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${backendUrl}/api/v1/:path*` }];
  },
};

export default nextConfig;
