// Verify the release contract of the v3 single-file service hub:
// icon masters/derivatives, manifest, inline CSP hashes, SSR template markers,
// rendered demo page reproducibility and size budgets.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { gzipSync } from 'node:zlib';
import { existsSync } from 'node:fs';
import { readFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import {
  ICONS, MANIFEST_COLORS, MANIFEST_PNG, PNG_TARGETS, SSR_MARKERS, SVG_MASTERS,
} from './hub-contract.mjs';

const root = new URL('../', import.meta.url);
const pathFor = (relative) => join(root.pathname, relative);
const read = (relative) => readFile(pathFor(relative));
const fail = (message) => { throw new Error(`hub assets: ${message}`); };
const sha256 = (value) => createHash('sha256').update(value).digest();
const short = (value) => sha256(value).toString('hex').slice(0, 12);
const cspHash = (text) => `'sha256-${sha256(text).toString('base64')}'`;

// 1. SVG masters are copied verbatim from hub-src/.
for (const name of SVG_MASTERS) {
  const [source, built] = await Promise.all([read(`hub-src/${name}`), read(`hub/${name}`)]);
  if (!source.equals(built)) fail(`${name} is not copied from hub-src`);
}

// 2. Raster derivatives: dimensions, PNG color type (opaque RGB vs silhouette), ICO sizes.
for (const [name, size, colorTypes] of PNG_TARGETS) {
  const file = await read(`hub/${name}`);
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  if (file.length < 33 || !file.subarray(0, 8).equals(signature)) fail(`${name} is not a PNG`);
  const width = file.readUInt32BE(16);
  const height = file.readUInt32BE(20);
  if (width !== size || height !== size) fail(`${name} must be ${size}x${size}, got ${width}x${height}`);
  if (!colorTypes.includes(file[25])) fail(`${name} has PNG color type ${file[25]}, expected ${colorTypes.join('/')}`);
}
const ico = await read('hub/favicon.ico');
if (ico.readUInt16LE(0) !== 0 || ico.readUInt16LE(2) !== 1) fail('favicon.ico header is invalid');
const icoCount = ico.readUInt16LE(4);
const icoSizes = new Set();
for (let i = 0; i < icoCount; i += 1) {
  const offset = 6 + i * 16;
  icoSizes.add(ico[offset] === 0 ? 256 : ico[offset]);
}
for (const size of [16, 32, 48]) if (!icoSizes.has(size)) fail(`favicon.ico is missing the ${size}px frame`);
// The single-file shell replaced these legacy artefacts.
for (const stale of ['hub/styles.css', 'hub/app.js', 'hub/icon-180.png']) {
  if (existsSync(pathFor(stale))) fail(`${stale} is a stale artefact and must not be shipped`);
}

// 3. Icon hash + manifest contract.
const iconParts = await Promise.all(ICONS.map((name) => read(`hub/${name}`)));
const iconHash = short(Buffer.concat(iconParts));
const manifestText = (await read('hub/manifest.webmanifest')).toString('utf8');
if (manifestText.includes('__ICON_HASH__')) fail('manifest still has __ICON_HASH__');
const manifest = JSON.parse(manifestText);
if (manifest.id !== './' || manifest.start_url !== './' || manifest.scope !== './') {
  fail('manifest id, start_url and scope must stay relative to the manifest');
}
if (manifest.background_color !== MANIFEST_COLORS.background_color || manifest.theme_color !== MANIFEST_COLORS.theme_color) {
  fail('manifest splash/theme colors drifted from the contract');
}
const entries = [...(manifest.icons || [])];
for (const shortcut of manifest.shortcuts || []) {
  const url = String(shortcut.url || '');
  if (!url.startsWith('./') || url.includes('..') || /^[a-z]+:/i.test(url)) fail(`shortcut URL must be relative: ${url}`);
  entries.push(...(shortcut.icons || []));
}
const purposes = new Set();
for (const icon of entries) {
  const source = String(icon.src || '');
  if (!source.startsWith('./') || source.includes('..') || !source.endsWith(`?v=${iconHash}`)) {
    fail(`icon URL must be relative and carry the icon hash: ${source}`);
  }
  const file = source.split('?', 1)[0].slice(2);
  if (!MANIFEST_PNG.has(file)) fail(`manifest references an unmanaged icon: ${file}`);
  if (icon.type !== 'image/png') fail(`manifest icon ${file} must be image/png`);
  const expected = PNG_TARGETS.find(([name]) => name === file)?.[1];
  if (icon.sizes !== `${expected}x${expected}`) fail(`manifest icon ${file} has wrong sizes ${icon.sizes}`);
  if (!purposes.has(icon.purpose) && icon.purpose) purposes.add(icon.purpose);
}
for (const purpose of ['any', 'maskable', 'monochrome']) {
  if (!purposes.has(purpose)) fail(`manifest is missing the ${purpose} purpose`);
}
const manifestHash = short(manifestText);

// 4. Shell: content hashes baked, SSR markers intact, inline-only assets, CSP matches route.
const shell = (await read('hub/shell.html')).toString('utf8');
for (const token of ['__ICON_HASH__', '__MANIFEST_HASH__', '/*__CSS__*/', '/*__APP__*/']) {
  if (shell.includes(token)) fail(`shell.html still contains ${token}`);
}
if (!shell.includes(`?v=${iconHash}`)) fail('shell.html does not reference the icon hash');
if (!shell.includes(`?v=${manifestHash}`)) fail('shell.html does not reference the manifest hash');
for (const marker of SSR_MARKERS) if (!shell.includes(`<!--@${marker}-->`)) fail(`shell.html is missing marker <!--@${marker}-->`);
for (const token of ['{{doc_title}}', '{{overall.label}}', '{{security.cert.dash}}', '{{sig}}', '{{empty.hidden}}', '{{holiday.attr}}']) {
  if (!shell.includes(token)) fail(`shell.html is missing token ${token}`);
}
if (/<script[^>]+\bsrc=/.test(shell)) fail('shell.html must not load external scripts');
if (/<link[^>]+rel=["']?stylesheet/.test(shell)) fail('shell.html must not load external stylesheets');
const scripts = [...shell.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const styles = [...shell.matchAll(/<style>([\s\S]*?)<\/style>/g)].map((m) => m[1]);
if (scripts.length !== 2) fail(`shell.html must inline 2 scripts, found ${scripts.length}`);
if (styles.length !== 1) fail(`shell.html must inline 1 stylesheet, found ${styles.length}`);

const route = (await read('routes/10-hub.caddy')).toString('utf8');
const csp = route.match(/^\s*\?Content-Security-Policy "([^"]*)"\s*$/m)?.[1];
if (!csp) fail('routes/10-hub.caddy has no CSP');
if (!csp.includes(`style-src 'self' ${cspHash(styles[0])}`)) fail('CSP style hash does not match shell.html');
for (const script of scripts) if (!csp.includes(cspHash(script))) fail('CSP script hash does not match shell.html');
if (!csp.includes("style-src-attr 'none'") || !csp.includes("script-src-attr 'none'")) fail('CSP must forbid inline style/script attributes');
const hubPath = route.split('\n').find((line) => line.trim().startsWith('@hub path')) || '';
for (const required of ['/ ', '/index.html', '/manifest.webmanifest', '/status.json', ...ICONS.map((name) => `/${name} `)]) {
  if (!`${hubPath} ` .includes(required)) fail(`@hub path matcher is missing ${required.trim()}`);
}
if (hubPath.includes('/shell.html') || hubPath.includes('/styles.css') || hubPath.includes('/app.js')) fail('@hub path matcher exposes removed files');
const iconsPath = route.split('\n').find((line) => line.trim().startsWith('@icons path')) || '';
for (const name of ICONS) if (!iconsPath.includes(`/${name}`)) fail(`@icons matcher is missing /${name}`);

// 5. Rendered page: fully populated, reproducible from the demo snapshot, within budget.
const index = (await read('hub/index.html')).toString('utf8');
if (index.includes('{{') || index.includes('<!--@')) fail('hub/index.html still has unresolved placeholders');
for (const needle of ['data-stat="availability"', 'data-id="hub"', 'data-id="chx"', 'data-meter="load"', 'data-row="primary"', 'data-row="tls"', 'data-level="g"', 'id=pulse-segs']) {
  if (!index.includes(needle)) fail(`hub/index.html is missing ${needle}`);
}
if (!/<section[^>]*\bid="?alerts"?[^>]*\bhidden\b/.test(index)) fail('healthy demo page must hide the alert ribbon');
if (!/<body[^>]*\bdata-holiday="newyear"/.test(index)) fail('demo page should carry the New Year layer');
const temp = pathFor(`hub/.verify-${process.pid}.html`);
try {
  execFileSync('python3', [pathFor('lib/edge/render.py'), '--demo', '--shell', pathFor('hub/shell.html'), '--out', temp], { stdio: 'pipe' });
  const rendered = (await readFile(temp)).toString('utf8');
  if (rendered !== index) fail('hub/index.html is not reproducible; run `npm run build`');
} finally {
  await rm(temp, { force: true });
}
const shellBytes = Buffer.byteLength(shell);
const indexBytes = Buffer.byteLength(index);
const gzipBytes = gzipSync(Buffer.from(index), { level: 9 }).length;
if (shellBytes > 57_000) fail(`shell.html is ${shellBytes} bytes (budget 57000)`);
if (indexBytes > 72_000) fail(`index.html is ${indexBytes} bytes (budget 72000)`);
if (gzipBytes > 20_000) fail(`index.html gzip is ${gzipBytes} bytes (budget 20000)`);

console.log(`hub assets: ${SVG_MASTERS.length} SVG masters, ${PNG_TARGETS.length} PNG derivatives, ICO 16/32/48, manifest, CSP and SSR contract verified`);
console.log(`hub sizes: shell=${shellBytes}B index=${indexBytes}B gzip=${gzipBytes}B icons=${iconHash} manifest=${manifestHash}`);
