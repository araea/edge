// Shared release contract between build-hub.mjs and verify-hub-assets.mjs.
export const ICONS = [
  'icon.svg',
  'favicon.svg',
  'favicon-32.png',
  'favicon.ico',
  'apple-touch-icon.png',
  'mask-icon.svg',
  'icon-192.png',
  'icon-512.png',
  'icon-192-maskable.png',
  'icon-512-maskable.png',
  'icon-monochrome.png',
];

export const SVG_MASTERS = ['icon.svg', 'favicon.svg', 'icon-maskable.svg', 'icon-monochrome.svg', 'mask-icon.svg'];

// [file, width, allowed PNG color types (2 = RGB, 3 = opaque palette, 6 = RGBA silhouette)]
export const PNG_TARGETS = [
  ['favicon-32.png', 32, [2]],
  ['apple-touch-icon.png', 180, [3]],
  ['icon-192.png', 192, [3]],
  ['icon-512.png', 512, [3]],
  ['icon-192-maskable.png', 192, [3]],
  ['icon-512-maskable.png', 512, [3]],
  ['icon-monochrome.png', 512, [6]],
];

export const MANIFEST_PNG = new Set([
  'icon-192.png', 'icon-512.png', 'icon-192-maskable.png', 'icon-512-maskable.png', 'icon-monochrome.png',
]);

export const MANIFEST_COLORS = { background_color: '#081120', theme_color: '#081120' };

export const SSR_MARKERS = ['segments', 'stats', 'warnings', 'services', 'meters', 'link-rows', 'sec-rows'];
