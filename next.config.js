/** @type {import('next').NextConfig} */
const nextConfig = {
  allowedDevOrigins: process.env.NODE_ENV === 'development' ? ['127.0.0.1'] : [],
  rewrites: async () => {
    return [
      {
        source: '/api/:path*',
        destination:
          process.env.NODE_ENV === 'development'
            ? 'http://127.0.0.1:5328/api/:path*'
            : '/api/',
      },
    ]
  },
  experimental: {
    proxyTimeout: 1000 * 60 * 60,
  },
}

module.exports = nextConfig
