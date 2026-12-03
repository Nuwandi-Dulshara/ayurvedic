import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { existsSync, readFileSync } from 'node:fs';

const manifest = new URL('./image-manifest.json', import.meta.url);
const imageModule = 'virtual:available-images';

function availableImages() {
  return {
    name: 'ayurgenix-available-images',
    resolveId(id) { if (id === imageModule) return '\0' + id; },
    load(id) {
      if (id !== '\0' + imageModule) return;
      const images = JSON.parse(readFileSync(manifest, 'utf8'));
      const available = images.filter(image => existsSync(new URL('./' + image.path.replace('frontend/', ''), import.meta.url)));
      return 'export default ' + JSON.stringify(available.map(image => image.filename));
    },
  };
}

export default defineConfig({
  plugins: [react(), availableImages()],
  test: { environment: 'jsdom', setupFiles: ['./tests/setup.js'] },
});
