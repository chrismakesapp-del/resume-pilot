/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  transpilePackages: ["@resumepilot/shared-types", "@resumepilot/ui"],
};

export default nextConfig;
