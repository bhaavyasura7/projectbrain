const apiOrigin = process.env.PROJECTBRAIN_API_ORIGIN;
module.exports = {
  devIndicators: false,
  async rewrites() {
    return apiOrigin
      ? [{ source: "/api/:path*", destination: apiOrigin.replace(/\/$/, "") + "/:path*" }]
      : [];
  },
};
