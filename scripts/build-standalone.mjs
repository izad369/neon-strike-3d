// Builds the deployable game artifacts into ./dist:
//   index.html       — tiny loader shell (a few KB): shows the LOADING screen,
//                      then downloads game.js with HTTP-Range resume + retries.
//                      Why: some Iranian mobile ISPs (MCI/Hamrahe Aval) kill
//                      large HTTP responses mid-stream, so a 2.8MB single-file
//                      index.html never arrives; a small shell always does.
//   game.js          — the actual game bundle (fonts + GLB + JS), URL-versioned
//                      by content hash (?v=<sha256>) so it caches immutably.
//   neon-strike.html — classic single-file build (offline APK / file:// use).
import * as esbuild from 'esbuild';
import { createHash } from 'crypto';
import { mkdirSync, writeFileSync, readFileSync, rmSync } from 'fs';
import { dirname, join } from 'path';
import { fileURLToPath } from 'url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');

const result = await esbuild.build({
  entryPoints: [join(root, 'src/game/standalone.ts')],
  bundle: true,
  minify: true,
  write: false,
  format: 'iife',
  target: ['es2020'],
  legalComments: 'none',
  define: { 'process.env.NODE_ENV': '"production"' },
  logLevel: 'info',
});

const jsRaw = result.outputFiles[0].text;
// guard against accidental </script> termination inside INLINE html js
// (game.js is a real external file and keeps the unescaped source)
const jsEsc = jsRaw.replace(/<\/script/gi, '<\\/script');

// embed the soldier avatar (base64) so the single file stays fully self-contained
let soldierEmbed = '';
try {
  const glb = readFileSync(join(root, 'public', 'soldier.glb'));
  const b64 = glb.toString('base64');
  soldierEmbed = `globalThis.__NS_SOLDIER_GLB__="${b64}";`;
  console.log(`  soldier.glb embedded (${(b64.length / 1024 / 1024).toFixed(2)} MB base64)`);
} catch {
  console.warn('  public/soldier.glb not found — avatars fall back to blocky soldiers');
}

// Fonts are embedded as base64 data URIs (see scripts/fonts-inline.css).
// Rationale: mobile ISPs in Iran (e.g. Hamrahe Aval) blackhole fonts.googleapis.com,
// and a pending render-blocking <link> stylesheet keeps the inline game script from
// ever running -> the page stays on the static LOADING div forever. Inlining makes
// the single file 100% self-contained (also fixes the Android APK/WebView case).
let fontsInline = '';
try {
  fontsInline = '<style>\n' + readFileSync(join(root, 'scripts', 'fonts-inline.css'), 'utf8') + '</style>';
  console.log('  fonts inlined from scripts/fonts-inline.css');
} catch {
  fontsInline = [
    '<link rel="preconnect" href="https://fonts.googleapis.com" />',
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />',
    '<link href="https://fonts.googleapis.com/css2?family=Black+Ops+One&family=Rajdhani:wght@500;600;700&display=swap" rel="stylesheet" />',
  ].join('\n');
  console.warn('  scripts/fonts-inline.css missing — falling back to Google Fonts <link>');
}

const outDir = join(root, 'dist');
mkdirSync(outDir, { recursive: true });

// 1) game.js — font injection + soldier GLB + bundle (raw, unescaped JS).
//    standalone.ts boots immediately when injected after DOMContentLoaded.
const fontsCss = (() => {
  try {
    const css = readFileSync(join(root, 'scripts', 'fonts-inline.css'), 'utf8');
    console.log('  fonts inlined from scripts/fonts-inline.css');
    return css;
  } catch {
    console.warn('  scripts/fonts-inline.css missing — the game falls back to system fonts');
    return '';
  }
})();
const fontInject = fontsCss
  ? `(function(){try{var css=${JSON.stringify(fontsCss)};var st=document.createElement("style");st.textContent=css;document.head.appendChild(st)}catch(e){}})();\n`
  : '';
const gameJs = fontInject + soldierEmbed + jsRaw + '\n';
const gameJsPath = join(outDir, 'game.js');
writeFileSync(gameJsPath, gameJs);

// 2) index.html — loader shell + 32KB part files. Iranian mobile ISPs cut
//    large responses AND strip Range/Content-Length, so the shell downloads
//    game.js as many small part files (parts/<hash>/pNNN) instead.
let shell = readFileSync(join(root, 'scripts', 'shell-template.html'), 'utf8');
const hash = createHash('sha256').update(gameJs).digest('hex').slice(0, 12);
const PART_SIZE = 32768;
const gameBytes = Buffer.from(gameJs, 'utf8');
const count = Math.ceil(gameBytes.length / PART_SIZE);
const partsRoot = join(outDir, 'parts');
try { rmSync(partsRoot, { recursive: true }); } catch {}
const hashDir = join(partsRoot, hash);
mkdirSync(hashDir, { recursive: true });
const sizes = [];
for (let i = 0; i < count; i++) {
  const chunk = gameBytes.subarray(i * PART_SIZE, (i + 1) * PART_SIZE);
  writeFileSync(join(hashDir, `p${String(i).padStart(3, '0')}`), chunk);
  sizes.push(chunk.length);
}
shell = shell.replace('__PART_COUNT__', String(count));
shell = shell.replace('__PART_SIZES__', JSON.stringify(sizes));
shell = shell.replace('__TOTAL_BYTES__', String(gameBytes.length));
shell = shell.replace('__GAME_HASH__', hash);
writeFileSync(join(outDir, 'index.html'), shell);

// 3) neon-strike.html — classic single-file build (offline APK / file:// use)
const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
<title>DESERT STRIKE 3D — Online & Offline Military FPS</title>
<meta name="description" content="Desert military arena FPS. Play offline vs bots or host peer-to-peer online matches. Single file, no server needed." />
<meta name="theme-color" content="#171410" />
${fontsInline}
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='18' fill='%23171410'/><path d='M28 22 L50 50 L28 78' stroke='%23d6b96a' stroke-width='10' fill='none' stroke-linecap='round' stroke-linejoin='round'/><path d='M56 22 L78 50 L56 78' stroke='%237d8f4e' stroke-width='10' fill='none' stroke-linecap='round' stroke-linejoin='round'/></svg>" />
<style>
  html, body { margin: 0; padding: 0; background: #171410; overflow: hidden; height: 100%; }
  #ns-boot { position: fixed; inset: 0; display: flex; align-items: center; justify-content: center;
    font-family: 'Black Ops One', 'Segoe UI', sans-serif; color: #cdb27a; letter-spacing: 5px; font-size: 16px; z-index: 1; }
</style>
</head>
<body>
<div id="ns-boot">LOADING DESERT STRIKE…</div>
<script>
${soldierEmbed}
${jsEsc}
</script>
</body>
</html>
`;
const outPath = join(outDir, 'neon-strike.html');
writeFileSync(outPath, html);

console.log(`✔ Built dist/game.js (${(gameJs.length / 1024 / 1024).toFixed(2)} MB, hash=${hash})`);
console.log(`✔ Built dist/index.html loader shell (${(shell.length / 1024).toFixed(1)} KB) + ${count} parts (32KB each)`);
console.log(`✔ Built dist/neon-strike.html single-file (${(html.length / 1024 / 1024).toFixed(2)} MB)`);
