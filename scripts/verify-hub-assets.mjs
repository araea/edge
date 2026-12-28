import { readFile } from "node:fs/promises";
import { join } from "node:path";

const root = new URL("../", import.meta.url);
const pathFor = (relative) => join(root.pathname, relative);
const sourceSvg = ["icon.svg", "icon-maskable.svg", "icon-monochrome.svg", "mask-icon.svg"];
const pngSizes = new Map([
  ["favicon-32.png", 32],
  ["apple-touch-icon.png", 180],
  ["icon-180.png", 180],
  ["icon-192.png", 192],
  ["icon-512.png", 512],
  ["icon-192-maskable.png", 192],
  ["icon-512-maskable.png", 512],
  ["icon-monochrome.png", 512],
]);

const read = (relative) => readFile(pathFor(relative));
const fail = (message) => {
  throw new Error(`hub assets: ${message}`);
};

for (const name of sourceSvg) {
  const [source, built] = await Promise.all([
    read(`hub-src/${name}`),
    read(`hub/${name}`),
  ]);
  if (!source.equals(built)) fail(`${name} is not copied from hub-src`);
}

for (const [name, size] of pngSizes) {
  const file = await read(`hub/${name}`);
  if (file.length < 33 || !file.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))) {
    fail(`${name} is not a PNG`);
  }
  const width = file.readUInt32BE(16);
  const height = file.readUInt32BE(20);
  if (width !== size || height !== size) fail(`${name} must be ${size}x${size}`);
}

const html = (await read("hub/index.html")).toString("utf8");
const manifestText = (await read("hub/manifest.webmanifest")).toString("utf8");
for (const token of ["__ICON_HASH__", "__MANIFEST_HASH__"]) {
  if (!html.includes(token)) fail(`hub/index.html is missing ${token}`);
}
if (!manifestText.includes("__ICON_HASH__")) fail("manifest is missing __ICON_HASH__");
const manifest = JSON.parse(manifestText);
if (manifest.id !== "./" || manifest.start_url !== "./" || manifest.scope !== "./") {
  fail("manifest id, start_url and scope must stay relative to the manifest");
}
if (manifest.background_color !== "#0d1c1d" || manifest.theme_color !== "#0d1c1d") {
  fail("manifest splash colors must match the icon background");
}
const icons = [...(manifest.icons || [])];
for (const shortcut of manifest.shortcuts || []) icons.push(...(shortcut.icons || []));
for (const icon of icons) {
  const source = String(icon.src || "");
  if (!source.startsWith("./") || source.includes("../")) fail(`icon URL must be relative: ${source}`);
  const path = source.split("?", 1)[0].slice(2);
  if (!pngSizes.has(path)) fail(`manifest references an unmanaged icon: ${path}`);
}
const requiredPurposes = new Set((manifest.icons || []).map((icon) => icon.purpose));
for (const purpose of ["any", "maskable", "monochrome"]) {
  if (!requiredPurposes.has(purpose)) fail(`manifest is missing ${purpose} purpose`);
}
console.log(`hub assets: ${sourceSvg.length} SVG masters and ${pngSizes.size} PNG derivatives verified`);
