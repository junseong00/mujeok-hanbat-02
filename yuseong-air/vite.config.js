export default {
  server: {
    proxy: { '/api': 'http://127.0.0.1:8174' },
    fs: { deny: ['.reference/**', '**/.env*', '**/*.sqlite*', '**/.git/**', 'var/**'] },
  },
  build: { target: 'es2022' },
}
