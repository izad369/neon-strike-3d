import { mountGame } from './main';

// Standalone entry (single-file build target). Styles + everything else are
// injected by the game itself, so this works from file:// or any static host.
//
// Boot rules:
//  - try/catch: a boot error is shown on the boot screen instead of leaving an
//    endless "LOADING DESERT STRIKE" message.
//  - readyState check: the loader shell (dist/index.html) fetches game.js and
//    injects it AFTER DOMContentLoaded has already fired, so a plain listener
//    would never run. Boot immediately when the document is already loaded.
function boot() {
  const holder = document.createElement('div');
  document.body.appendChild(holder);
  try {
    mountGame(holder);
    document.getElementById('ns-boot')?.remove();
  } catch (e) {
    const bootEl = document.getElementById('ns-boot');
    if (bootEl) bootEl.textContent = `Boot error: ${e instanceof Error ? e.message : String(e)}`;
  }
}

if (document.readyState === 'loading') {
  window.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}
