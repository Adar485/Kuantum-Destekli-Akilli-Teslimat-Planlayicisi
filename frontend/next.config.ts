import type { NextConfig } from 'next';
const config: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  devIndicators: false,
  async rewrites() {
    const target = process.env.API_PROXY_TARGET?.trim();
    if (!target) return [];
    const url = new URL(target);
    if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
      throw new Error('API_PROXY_TARGET must be an HTTPS origin, for example https://example.onrender.com');
    }
    return [{ source: '/api/v1/:path*', destination: `${url.origin}/api/v1/:path*` }];
  },
};
export default config;
