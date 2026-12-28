// Build hub-src/ into the production hub/ tree.
//
// v3 pipeline:
//   1. inline minified CSS + JS into one single-file shell (no render-blocking
//      subresources; hub-src/index.html keeps SSR tokens and <!--@list--> markers);
//   2. hash the icon set and generate the content-hashed manifest;
//   3. compute CSP hashes for the inline <style> and <script> blocks and write
//      them into routes/10-hub.caddy (deploy/install.sh re-verifies the contract);
//   4. render hub/index.html from the demo snapshot via lib/edge/render.py so
//      the committed page is a deterministic, fully populated example.
//
// Dev-only tooling: the server serves static files and the collector re-renders
// index.html every 30 s; there is no runtime build step or dependency.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { readFile, writeFile, rename, stat } from 'node:fs/promises';
import { join } from 'node:path';
import { transform } from 'esbuild';
import { minify as minifyHtml } from 'html-minifier-terser';

const root = new URL('../', import.meta.url);
const fromRoot = (...parts) => join(root.pathname, ...parts);
const read = (relative) => readFile(fromRoot(relative), 'utf8');
// Replace each asset atomically so a concurrent static server never observes a
// half-written bundle during a build or deploy.
const write = async (relative, text) => {
  const temp = fromRoot(`${relative}.${process.pid}.tmp`);
  await writeFile(temp, text);
  await rename(temp, fromRoot(relative));
};
const sha256 = (value) => createHash('sha256').update(value).digest();
const short = (value) => sha256(value).toString('hex').slice(0, 12);

import { ICONS } from './hub-contract.mjs';

const [htmlSrc, cssSrc, jsSrc, manifestSrc] = await Promise.all([
  read('hub-src/index.html'),
  read('hub-src/styles.css'),
  read('hub-src/app.js'),
  read('hub-src/manifest.webmanifest'),
]);

const [jsOut, cssOut] = await Promise.all([
  transform(jsSrc, { loader: 'js', minify: true, target: 'es2020', charset: 'utf8', legalComments: 'none' }),
  transform(cssSrc, { loader: 'css', minify: true, charset: 'utf8', legalComments: 'none' }),
]);

const iconParts = await Promise.all(ICONS.map((name) => readFile(fromRoot('hub', name))));
const iconHash = short(Buffer.concat(iconParts));
const manifest = manifestSrc.replaceAll('__ICON_HASH__', iconHash);
JSON.parse(manifest);
const manifestHash = short(manifest);

let html = htmlSrc
  .replace('/*__CSS__*/', () => cssOut.code)
  .replace('/*__APP__*/', () => jsOut.code)
  .replaceAll('__ICON_HASH__', iconHash)
  .replaceAll('__MANIFEST_HASH__', manifestHash);

html = (await minifyHtml(html, {
  collapseWhitespace: true,
  conservativeCollapse: true,
  removeComments: true,
  ignoreCustomComments: [/^!/, /^@/],
  ignoreCustomFragments: [/\{\{[\s\S]*?\}\}/g],
  minifyCSS: false,
  minifyJS: false,
  keepClosingSlash: true,
  removeAttributeQuotes: true,
  caseSensitive: true,
})).trim();

// CSP hashes for every inline block. Scripts are the boot snippet in <head>
// and the client runtime at the end of <body>; the stylesheet is inlined too.
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const styles = [...html.matchAll(/<style>([\s\S]*?)<\/style>/g)].map((m) => m[1]);
if (scripts.length !== 2) throw new Error(`build: expected 2 inline scripts, found ${scripts.length}`);
if (styles.length !== 1) throw new Error(`build: expected 1 inline style block, found ${styles.length}`);
const hash = (text) => `'sha256-${sha256(text).toString('base64')}'`;
const csp = [
  "default-src 'self'",
  "img-src 'self' data:",
  `style-src 'self' ${hash(styles[0])}`,
  "style-src-attr 'none'",
  `script-src 'self' ${scripts.map(hash).join(' ')}`,
  "script-src-attr 'none'",
  "connect-src 'self'",
  "manifest-src 'self'",
  "font-src 'self'",
  "media-src 'none'",
  "object-src 'none'",
  "worker-src 'none'",
  "frame-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
  "frame-ancestors 'none'",
].join('; ');

// Keep routes/10-hub.caddy's CSP line generated, never hand-edited.
const routePath = 'routes/10-hub.caddy';
const route = await read(routePath);
const cspLine = `\t\t?Content-Security-Policy "${csp}"`;
if (!/^\s*\?Content-Security-Policy ".*"$/m.test(route)) throw new Error('build: routes/10-hub.caddy has no CSP line');
const nextRoute = route.replace(/^\s*\?Content-Security-Policy ".*"$/m, () => cspLine);
if (nextRoute !== route) await write(routePath, nextRoute);

await write('hub/manifest.webmanifest', manifest);
await write('hub/shell.html', html);

execFileSync('python3', [fromRoot('lib/edge/render.py'), '--demo', '--shell', fromRoot('hub/shell.html'), '--out', fromRoot('hub/index.html')], { stdio: 'pipe' });

const sizes = {};
for (const name of ['shell.html', 'index.html', 'manifest.webmanifest']) sizes[name] = (await stat(fromRoot('hub', name))).size;
console.log(JSON.stringify({ ...sizes, icons: iconHash, manifest: manifestHash, cspReady: true }));
