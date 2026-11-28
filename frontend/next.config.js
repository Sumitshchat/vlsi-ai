/** @type {import('next').NextConfig} */
const nextConfig = {
  // Backend API URL (set this in Vercel env vars for production)
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  },
};

module.exports = nextConfig;
