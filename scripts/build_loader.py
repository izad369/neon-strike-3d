#!/usr/bin/env python3
"""Build the loader architecture from the existing full single-file build.

dist/neon-strike.html (full v3.12.1 + inlined fonts) is split into:
  dist/game.js           — font CSS injection + game bundle (tail patched:
                           boots when injected AFTER DOMContentLoaded), kept
                           for debugging/direct download
  dist/parts/<hash>/pNNN — game.js sliced into 32KB part files. Iranian
                           mobile ISPs (MCI) cut large responses mid-stream
                           AND their proxy strips Range/Content-Length, so
                           the shell downloads the game as many SMALL files
                           (each arrives like the shell does) instead of one
                           2.8MB stream or Range-resumed windows.
  dist/index.html        — loader shell (scripts/shell-template.html): shows
                           the LOADING screen + progress bar, fetches the
                           parts 6-at-a-time with per-part retries, validates
                           sizes against the manifest, assembles, boots.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess

REPO = "/home/z/my-project/ns3d"
FULL = f"{REPO}/dist/neon-strike.html"
SHELL_TPL = f"{REPO}/scripts/shell-template.html"
PART_SIZE = 32768  # 32KB — safely below the observed ~50-60KB MCI cut point

TAIL_OLD = ('window.addEventListener("DOMContentLoaded",()=>{let s=document.createElement("div");'
            'document.body.appendChild(s),H1(s),document.getElementById("ns-boot")?.remove()});})();')
TAIL_NEW = ('var nsBoot=()=>{let s=document.createElement("div");document.body.appendChild(s);'
            'try{H1(s);document.getElementById("ns-boot")?.remove()}catch(e){'
            'let nb=document.getElementById("ns-boot");if(nb)nb.textContent="Boot error: "+(e&&e.message||e)}};'
            'document.readyState==="loading"?window.addEventListener("DOMContentLoaded",nsBoot):nsBoot();})();')


def main():
    html = open(FULL, encoding='utf-8').read()
    print(f"source full file: {len(html)} bytes")

    # --- extract fonts CSS (first <style> block, marked by the Fonts-inlined comment)
    m = re.search(r'<style>\s*(/\* Fonts inlined.*?)</style>', html, re.S)
    assert m, "fonts style block not found in full file"
    fonts_css = m.group(1)
    assert 'data:font/woff2;base64,' in fonts_css
    print(f"fonts css: {len(fonts_css)} bytes ({fonts_css.count('@font-face')} @font-face)")

    # --- extract the game bundle (the single big inline <script>)
    start = html.rfind('<script>')
    end = html.rfind('</script>')
    assert start != -1 and end > start, "bundle script not found"
    bundle = html[start + len('<script>'):end].strip()
    assert '__NS_SOLDIER_GLB__' in bundle[:200], "soldier GLB embed missing at bundle start"
    assert bundle.count(TAIL_OLD) == 1, f"tail not found exactly once ({bundle.count(TAIL_OLD)})"
    bundle = bundle.replace(TAIL_OLD, TAIL_NEW)
    print(f"bundle js: {len(bundle)} bytes (tail patched: readyState boot + try/catch)")

    # --- game.js = font injection + bundle
    font_inject = ('(function(){try{var css=' + json.dumps(fonts_css) + ';'
                   'var st=document.createElement("style");st.textContent=css;'
                   'document.head.appendChild(st)}catch(e){}})();\n')
    game_js = font_inject + bundle + "\n"
    with open(f"{REPO}/dist/game.js", "w", encoding='utf-8') as f:
        f.write(game_js)
    print(f"dist/game.js written: {len(game_js)} bytes")

    # --- slice game.js into 32KB part files under dist/parts/<hash>/
    data = game_js.encode('utf-8')
    h = hashlib.sha256(data).hexdigest()[:12]
    count = (len(data) + PART_SIZE - 1) // PART_SIZE
    parts_dir = f"{REPO}/dist/parts"
    hash_dir = f"{parts_dir}/{h}"
    # remove parts of older builds (each build gets its own hash dir)
    if os.path.isdir(parts_dir):
        for d in os.listdir(parts_dir):
            if d != h:
                shutil.rmtree(f"{parts_dir}/{d}")
    os.makedirs(hash_dir, exist_ok=True)
    sizes = []
    for i in range(count):
        chunk = data[i * PART_SIZE:(i + 1) * PART_SIZE]
        with open(f"{hash_dir}/p{i:03d}", "wb") as f:
            f.write(chunk)
        sizes.append(len(chunk))
    assert sum(sizes) == len(data)
    print(f"dist/parts/{h}/: {count} parts written (sizes {min(sizes)}..{max(sizes)} B, total {len(data)})")

    # --- shell index.html
    shell = open(SHELL_TPL, encoding='utf-8').read()
    for ph in ('__PART_COUNT__', '__PART_SIZES__', '__TOTAL_BYTES__', '__GAME_HASH__'):
        assert ph in shell, f"placeholder {ph} missing in shell template"
    shell = shell.replace('__PART_COUNT__', str(count))
    shell = shell.replace('__PART_SIZES__', json.dumps(sizes, separators=(',', ':')))
    shell = shell.replace('__TOTAL_BYTES__', str(len(data)))
    shell = shell.replace('__GAME_HASH__', h)
    with open(f"{REPO}/dist/index.html", "w", encoding='utf-8') as f:
        f.write(shell)
    print(f"dist/index.html written: {len(shell)} bytes (parts/{h}/, {count} parts)")

    # --- validations
    subprocess.run(["node", "--check", f"{REPO}/dist/game.js"], check=True)
    print("node --check game.js: syntax OK")
    sm = re.search(r'<script>(.*?)</script>', shell, re.S)
    assert sm, "shell script not found"
    open("/tmp/shell_loader.js", "w").write(sm.group(1))
    subprocess.run(["node", "--check", "/tmp/shell_loader.js"], check=True)
    print("node --check shell loader: syntax OK")
    for name, content in (("game.js", game_js), ("index.html", shell)):
        assert 'https://fonts.googleapis.com' not in content, f"external font ref left in {name}"
        assert 'fonts.gstatic.com' not in content, f"external gstatic ref left in {name}"
        assert '__PART_' not in content and '__GAME_HASH__' not in content and '__TOTAL_BYTES__' not in content, \
            f"unreplaced placeholder left in {name}"
    assert f"parts/{h}/p" in shell and f"var COUNT = {count};" in shell
    # sanity: reassemble parts and compare byte-for-byte with game.js
    joined = b''.join(open(f"{hash_dir}/p{i:03d}", 'rb').read() for i in range(count))
    assert joined == data, "reassembled parts differ from game.js"
    print("OK — no external font refs, no placeholders, parts reassemble byte-identical")


if __name__ == "__main__":
    main()
