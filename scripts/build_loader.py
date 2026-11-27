#!/usr/bin/env python3
"""Build the loader architecture from the existing full single-file build.

dist/neon-strike.html (full v3.12.1 + inlined fonts) is split into:
  dist/game.js    — font CSS injection + game bundle (tail patched: boots when
                    injected AFTER DOMContentLoaded + try/catch boot errors)
  dist/index.html — tiny loader shell (scripts/shell-template.html) that shows
                    the LOADING screen and fetches game.js with Range resume.

Why: Iranian mobile ISPs (MCI) cut large HTTP responses mid-stream; small
responses pass. A ~3KB shell always arrives; game.js downloads in resumable
pieces instead of one 2.8MB stream that never completes.
"""
import hashlib
import json
import re
import subprocess
import sys

REPO = "/home/z/my-project/ns3d"
FULL = f"{REPO}/dist/neon-strike.html"
SHELL_TPL = f"{REPO}/scripts/shell-template.html"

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

    # --- shell index.html
    shell = open(SHELL_TPL, encoding='utf-8').read()
    h = hashlib.sha256(game_js.encode()).hexdigest()[:12]
    assert '__GAME_HASH__' in shell
    shell = shell.replace('__GAME_HASH__', h)
    with open(f"{REPO}/dist/index.html", "w", encoding='utf-8') as f:
        f.write(shell)
    print(f"dist/index.html written: {len(shell)} bytes (game.js?v={h})")

    # --- validations
    subprocess.run(["node", "--check", f"{REPO}/dist/game.js"], check=True)
    print("node --check game.js: syntax OK")
    subprocess.run(["node", "--check", f"{REPO}/dist/index.html".replace('index.html', 'shell_check.js')], check=False) if False else None
    # shell script syntax: extract its inline script and check
    sm = re.search(r'<script>(.*?)</script>', shell, re.S)
    assert sm, "shell script not found"
    open("/tmp/shell_loader.js", "w").write(sm.group(1))
    subprocess.run(["node", "--check", "/tmp/shell_loader.js"], check=True)
    print("node --check shell loader: syntax OK")
    for name, content in (("game.js", game_js), ("index.html", shell)):
        assert 'https://fonts.googleapis.com' not in content, f"external font ref left in {name}"
        assert 'fonts.gstatic.com' not in content, f"external gstatic ref left in {name}"
    assert shell.count('game.js?v=' + h) == 1
    print("OK — no external font references; hash wired")


if __name__ == "__main__":
    main()
