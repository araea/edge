// Build readable hub-src/ sources into compact production files in hub/.
// Dev-only tooling: the server runs static files with no build step or runtime deps.
import { readFile, writeFile, rename } from 'node:fs/promises';
import { transform } from 'esbuild';
import { minify as minifyHtml } from 'html-minifier-terser';

const root = new URL('../', import.meta.url);
const read = (name) => readFile(new URL(`hub-src/${name}`, root), 'utf8');
// Replace each asset atomically so a concurrent static server never observes a
// half-written bundle during a build or deploy.
const write = async (name, text) => {
  const target = new URL(`hub/${name}`, root);
  const temp = new URL(`hub/.${name}.${process.pid}.tmp`, root);
  await writeFile(temp, text);
  await rename(temp, target);
};

const [js, css, html] = await Promise.all([read('app.js'), read('styles.css'), read('index.html')]);
const [jsOut, cssOut] = await Promise.all([
  transform(js, { loader: 'js', minify: true, target: 'es2020', legalComments: 'none' }),
  transform(css, { loader: 'css', minify: true, legalComments: 'none' }),
]);
const htmlOut = (await minifyHtml(html, {
  collapseWhitespace: true,
  conservativeCollapse: true,
  removeComments: true,
  minifyCSS: false,
  minifyJS: false,
  keepClosingSlash: true,
  caseSensitive: true,
})).trim();
for (const token of ['__CSS_HASH__', '__JS_HASH__', '__ICON_HASH__', '__MANIFEST_HASH__']) {
  if (!htmlOut.includes(token)) throw new Error(`build: missing ${token}`);
}
await Promise.all([write('app.js', jsOut.code), write('styles.css', cssOut.code), write('index.html', htmlOut)]);
console.log(JSON.stringify({ index: Buffer.byteLength(htmlOut), styles: Buffer.byteLength(cssOut.code), app: Buffer.byteLength(jsOut.code) }));
