export default {
  server: {
    proxy: { '/api': 'http://127.0.0.1:' + (process.env.AIR_PORT || '8176') },
    fs: { deny: ['.reference/**', '**/.env*', '**/*.sqlite*', '**/.git/**', 'var/**'] },
  },
  build: { target: 'es2022' },
}
