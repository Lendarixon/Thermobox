#!/usr/bin/env python3
"""Build the Windows release of Thermobox into dist/Thermobox/ (+ zip).

What a build is:
  dist/Thermobox/
    Thermobox.exe          — Godot 4.7.2 release export (PCK embedded)
    runtime/python.exe     — Python 3.12 runtime (embeddable distribution)
    runtime/Lib/...        — numpy / numba / llvmlite (+ their dependencies)
    runtime/server/        — scripts/godot_server.py + thermobox/ (no tests, no reports,
                             no __pycache__, no .numba_cache)
    README.txt             — how to run

The exe finds the runtime relative to itself (BridgeClient patch in
docs/night_1114/W15_report.md): <exe dir>/runtime/python.exe and
<exe dir>/runtime/server/godot_server.py.

Usage
  python scripts/build_release.py                 # full build + zip
  python scripts/build_release.py --skip-python   # reuse dist/Thermobox/runtime
  python scripts/build_release.py --no-zip
  python scripts/build_release.py --verify        # also run the dist exe headless
                                                  # with --screenshot and check the
                                                  # world came up from dist/

Exit code 0 on success, 1 on the first failed step.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GODOT_DIR = ROOT / "godot"
DIST = ROOT / "dist"
OUT = DIST / "Thermobox"
ZIP_PATH = DIST / "Thermobox-windows-x64.zip"

GODOT_VERSION = "4.7.2"
GODOT_EXE = Path(r"C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe")
EXPORT_PRESET = "Windows Desktop"

PY_VERSION = "3.12.10"
PY_EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"

# Copied into runtime/server/. Everything the server imports lives here:
#   thermobox/  — the simulation package
#   ui/         — imported by thermobox/godot_bridge.py (`from ui.goals import ...`,
#                 the life-goal tracker the bridge reports); stdlib-only
#   play.py     — WorldSession.create() imports it for the standard world config
SERVER_TREES = ["thermobox", "ui"]
SERVER_FILES = ["scripts/godot_server.py", "play.py"]
# Never shipped: tests, caches, reports, docs, dev tooling.
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".numba_cache", "tests", "test", "reports",
             "docs", ".git", ".godot", "external_refs", ".wt", "venv"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".pstats", ".log"}


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    log("$ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=False, **kw)


def dir_size_mb(p: Path) -> float:
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total / (1024 * 1024)


# ------------------------------------------------------------------ export

def export_godot() -> Path:
    if not GODOT_EXE.exists():
        raise SystemExit(f"Godot console exe not found: {GODOT_EXE}")
    if not (GODOT_DIR / "export_presets.cfg").exists():
        raise SystemExit("godot/export_presets.cfg missing")
    tpl = Path(os.environ.get("APPDATA", "")) / "Godot" / "export_templates" / f"{GODOT_VERSION}.stable"
    if not (tpl / "windows_release_x86_64.exe").exists():
        raise SystemExit(
            f"Export templates missing: {tpl}\n"
            f"Download https://github.com/godotengine/godot/releases/download/{GODOT_VERSION}-stable/"
            f"Godot_v{GODOT_VERSION}-stable_export_templates.tpz and unpack its templates/ "
            f"into {tpl}"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / "Thermobox.exe"
    if exe.exists():
        exe.unlink()
    # --import first: the export uses the editor's import cache for assets.
    run([GODOT_EXE, "--headless", "--path", GODOT_DIR, "--import", "--quit"], timeout=600)
    rc = run([GODOT_EXE, "--headless", "--path", GODOT_DIR, "--export-release", EXPORT_PRESET, exe],
             timeout=600).returncode
    if rc != 0 or not exe.exists():
        raise SystemExit(f"Godot export failed (rc={rc})")
    log(f"exported {exe} ({exe.stat().st_size / 1048576:.1f} MB)")
    return exe


# ------------------------------------------------------------------ python

def _download(url: str, dest: Path) -> None:
    log(f"download {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        last = 0.0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            now = time.time()
            if now - last > 2.0:
                last = now
                pct = f"{100 * done / total:.0f}%" if total else f"{done >> 20} MB"
                print(f"  {pct}", flush=True)
    tmp.replace(dest)


def build_python_runtime() -> Path:
    rt = OUT / "runtime"
    if rt.exists():
        shutil.rmtree(rt)
    rt.mkdir(parents=True)
    cache = DIST / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    embed = cache / Path(PY_EMBED_URL).name
    if not embed.exists():
        _download(PY_EMBED_URL, embed)
    with zipfile.ZipFile(embed) as z:
        z.extractall(rt)
    log(f"unpacked embeddable Python {PY_VERSION}")

    # The embeddable distribution ignores site-packages unless it is enabled in
    # python312._pth; append the two paths pip installs into.
    pth = rt / "python312._pth"
    lines = pth.read_text(encoding="utf-8").splitlines() if pth.exists() else []
    for extra in ("Lib\\site-packages", "..\\Lib\\site-packages"):
        if extra not in lines:
            lines.append(extra)
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")

    py = rt / "python.exe"
    get_pip = cache / "get-pip.py"
    if not get_pip.exists():
        _download(GET_PIP_URL, get_pip)
    # -I (isolated) ignores the user site and PYTHONPATH so the runtime is
    # reproducible; the ._pth above already points at Lib\site-packages.
    rc = run([py, "-I", str(get_pip), "--no-warn-script-location",
              "--target", rt / "Lib" / "site-packages"], timeout=600).returncode
    if rc != 0:
        raise SystemExit(f"get-pip failed (rc={rc})")
    rc = run([py, "-m", "pip", "install", "--no-warn-script-location", "--no-cache-dir",
              "--target", rt / "Lib" / "site-packages",
              "-r", ROOT / "requirements-runtime.txt"], timeout=900).returncode
    if rc != 0:
        raise SystemExit(f"pip install failed (rc={rc})")
    # Prove the runtime can import what the server needs.
    probe = run([py, "-I", "-c", "import numpy, numba, llvmlite; print('py-ok', numpy.__version__, numba.__version__)"],
                capture_output=True, text=True, timeout=180)
    if probe.returncode != 0:
        raise SystemExit("bundled runtime cannot import numpy/numba:\n" + (probe.stderr or "")[-2000:])
    log(probe.stdout.strip())
    # pip itself and the get-pip leftovers are build tooling, not runtime.
    sp = rt / "Lib" / "site-packages"
    for junk in ("pip", "bin"):
        if (sp / junk).exists():
            shutil.rmtree(sp / junk)
    for junk in sp.glob("pip-*.dist-info"):
        shutil.rmtree(junk)
    # llvmlite ships a full LLVM static build (116 MB) for JIT; numba uses it.
    # Its own test suite is not needed at run time.
    for junk in sp.glob("llvmlite/tests"):
        shutil.rmtree(junk)
    log(f"runtime: {dir_size_mb(rt):.1f} MB")
    return rt


# ------------------------------------------------------------------ server

def copy_server() -> Path:
    srv = OUT / "runtime" / "server"
    if srv.exists():
        shutil.rmtree(srv)
    srv.mkdir(parents=True)

    def ignore(_dir: str, names: list[str]) -> set[str]:
        # Dot-entries (.test-*, .git, .pytest_cache, ...) are never shipped.
        return {n for n in names if n in SKIP_DIRS or n.startswith(".") or Path(n).suffix in SKIP_SUFFIXES}

    for tree in SERVER_TREES:
        shutil.copytree(ROOT / tree, srv / tree, ignore=ignore)
    for f in SERVER_FILES:
        # Keep the repo layout (runtime/server/scripts/godot_server.py +
        # runtime/server/thermobox/): godot_server.py puts its own parent.parent
        # on sys.path, so `import thermobox` resolves exactly as in the repo.
        dst = srv / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, dst)
    if not (srv / "thermobox" / "data").exists():
        log("WARNING: thermobox/data was not copied — the server needs its chemistry data")
    log(f"server package: {dir_size_mb(srv):.1f} MB")
    return srv


def write_readme() -> None:
    (OUT / "README.txt").write_text(
        "Thermobox — Windows x64 build\n"
        "=============================\n\n"
        "Run: Thermobox.exe (double-click). The main menu opens; choose a world.\n\n"
        "This build is self-contained: the simulation server (Python) is in\n"
        "runtime\\ and is started by the game automatically. No Python install needed.\n\n"
        "Saves and settings live in %APPDATA%\\Godot\\app_userdata\\Thermobox 3D Voxel Sandbox\\\n"
        "  settings.cfg   language / window / render scale / vsync / volume / camera sensitivity\n"
        "  saves\\*.npz    world checkpoints (+ .bridge.json sidecar)\n\n"
        "3D assets: Quaternius, CC0 1.0. Engine: Godot 4.7.2 (MIT).\n"
        "See the in-game Credits screen.\n",
        encoding="utf-8",
    )


# ------------------------------------------------------------------ verify

def verify() -> bool:
    """Run the dist exe headless-ish: main menu screenshot, then a world screenshot.

    A world screenshot proves the Python server was found and started from
    dist/ (the observer only captures after the bridge delivered `overworld`).
    """
    exe = OUT / "Thermobox.exe"
    shots = DIST / "verify"
    shots.mkdir(parents=True, exist_ok=True)
    ok = True

    # 1. Path resolution inside the exported build: the client must look for
    #    <exe dir>/runtime/python.exe and <exe dir>/runtime/server/scripts/godot_server.py.
    #    The probe must run from the exe's own directory (it uses the cwd when
    #    the exe is launched by absolute path from elsewhere).
    r = run([exe, "--", "--probe-paths"], capture_output=True, text=True, timeout=60, cwd=OUT)
    probe = [ln.strip() for ln in (r.stdout or "").splitlines() if "DIST_PROBE" in ln]
    for ln in probe:
        log("  " + ln)
    py_line = next((ln for ln in probe if "python=" in ln), "")
    srv_line = next((ln for ln in probe if "server=" in ln), "")
    rel_line = next((ln for ln in probe if " release=" in ln), "")
    # Lines look like "DIST_PROBE python=C:/.../python.exe exists=true".
    good = (str(OUT).replace("\\", "/").lower() in py_line.replace("\\", "/").lower()
            and "exists=true" in py_line.lower()
            and "exists=true" in srv_line.lower() and "release=true" in rel_line.lower())
    log(f"path probe: {'ok' if good else 'FAILED'}")
    ok = ok and good

    # 2. Main menu renders in the exported build.
    menu_png = shots / "menu.png"
    if menu_png.exists():
        menu_png.unlink()
    r = run([exe, "--", f"--screenshot={menu_png}"], capture_output=True, text=True, timeout=120, cwd=OUT)
    good = menu_png.exists() and "MENU_SHOT" in (r.stdout or "")
    log(f"menu shot: {'ok' if good else 'FAILED'}")
    ok = ok and good

    # 3. The bundled server answers RPC on its own: run it from dist with a
    #    throw-away stdio session and ask for `status`.
    py = OUT / "runtime" / "python.exe"
    srv = OUT / "runtime" / "server" / "scripts" / "godot_server.py"
    req = json.dumps({"id": 1, "cmd": "status"}) + "\n" + json.dumps({"id": 2, "cmd": "quit"}) + "\n"
    t0 = time.time()
    r = run([py, "-B", srv, "--seed", "1", "--size", "small", "--mode", "stdio"],
            input=req, capture_output=True, text=True, timeout=240, cwd=OUT / "runtime" / "server" / "scripts")
    st = _first_json(r.stdout)
    good = bool(st.get("ok")) and "data" in st and "tick" in st["data"]
    log(f"bundled server status: {'ok' if good else 'FAILED'} ({time.time() - t0:.0f}s)"
        + (f" tick={st['data'].get('tick')} alive={st['data'].get('alive')}" if good else ""))
    if not good:
        _dump(r)
    ok = ok and good

    # 4. `--preset` end-to-end: the same argv the menu produces
    #    (GameConfig.server_extra_args -> ["--preset", <name>]) must make the
    #    bundled server build the preset world, not a seed/size default. The
    #    seed is passed deliberately wrong (--seed 999999 --size medium) and the
    #    world's own `world_seed` from `overworld` must still be the preset's
    #    (thermobox/presets.py): that is what proves the flag was honoured.
    preset, want_seed = "reference", None
    try:
        sys.path.insert(0, str(ROOT))
        from thermobox.presets import preset_args  # noqa: E402  (repo copy, dev-side)
        want_seed = int(preset_args(preset)["seed"])
    except Exception as exc:  # pragma: no cover - repo always has the module
        log(f"  (cannot read thermobox/presets.py: {exc})")
    req = (json.dumps({"id": 1, "cmd": "overworld"}) + "\n"
           + json.dumps({"id": 2, "cmd": "quit"}) + "\n")
    t0 = time.time()
    r = run([py, "-B", srv, "--seed", "999999", "--size", "medium", "--mode", "stdio",
             "--preset", preset],
            input=req, capture_output=True, text=True, timeout=240, cwd=OUT / "runtime" / "server" / "scripts")
    ov = _first_json(r.stdout)
    data = ov.get("data") if isinstance(ov.get("data"), dict) else {}
    got_seed = data.get("world_seed")
    good = bool(ov.get("ok")) and got_seed is not None and (want_seed is None or int(got_seed) == want_seed)
    log(f"preset world: {'ok' if good else 'FAILED'} ({time.time() - t0:.0f}s)"
        + f" --preset {preset} -> seed={got_seed} (expected {want_seed}), "
          f"agents={len(data.get('agents') or [])}")
    if not good:
        _dump(r)
    ok = ok and good

    # 5. The exported exe runs its bundled server and renders a world: `--world`
    #    makes the main menu start a world instead of photographing itself, and
    #    the Observer only captures after the bridge delivered `overworld`, so a
    #    non-blank world screenshot means exe -> runtime/python.exe ->
    #    runtime/server/scripts/godot_server.py all worked inside dist.
    #    Tick 12 = local noon (sun_dir.y = cos(2*pi*(12/24 - 0.5)) = 1): at tick 0
    #    the sun is below the horizon and the world is legitimately dark.
    world_png = shots / "world.png"
    if world_png.exists():
        world_png.unlink()
    t0 = time.time()
    r = run([exe, "--", "--world", "--seed=1", "--size=small",
             f"--screenshot={world_png}", "--step-before-shot=12", "--cam=close"],
            capture_output=True, text=True, timeout=280, cwd=OUT)
    shot_line = next((ln.strip() for ln in (r.stdout or "").splitlines() if "OBSERVER_SHOT" in ln), "")
    stats = _png_stats(world_png)
    good = (world_png.exists() and bool(shot_line) and stats is not None
            and stats["distinct"] > 64 and stats["mean"] > 4.0)
    log(f"world shot: {'ok' if good else 'FAILED'} ({time.time() - t0:.0f}s) "
        + (f"{stats['w']}x{stats['h']} mean={stats['mean']:.1f} distinct={stats['distinct']}" if stats else "no png"))
    if shot_line:
        log("  " + shot_line)
    if not good:
        _dump(r)
    ok = ok and good
    return ok


def _first_json(stdout: str) -> dict:
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            return json.loads(line)
        except ValueError:
            continue
    return {}


def _dump(r: subprocess.CompletedProcess) -> None:
    log("  stdout: " + (r.stdout or "")[-800:])
    log("  stderr: " + (r.stderr or "")[-1500:])


def _png_stats(path: Path) -> dict | None:
    """Size, mean luma and number of distinct colours of a PNG (stdlib only).

    A blank frame (sky-only, black, or a single fill) has a handful of distinct
    values; a rendered world has thousands. Used to tell "the exe drew a world"
    from "the exe drew nothing".
    """
    if not path.exists() or path.stat().st_size == 0:
        return None
    import zlib

    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, idat, w, h, bitdepth, ctype = 8, bytearray(), 0, 0, 8, 6
    while pos < len(raw):
        (length,) = struct.unpack(">I", raw[pos:pos + 4])
        ctag = raw[pos + 4:pos + 8]
        body = raw[pos + 8:pos + 8 + length]
        if ctag == b"IHDR":
            w, h, bitdepth, ctype = struct.unpack(">IIBB", body[:10])
        elif ctag == b"IDAT":
            idat += body
        elif ctag == b"IEND":
            break
        pos += 12 + length
    if bitdepth != 8 or ctype not in (2, 6):
        return {"w": w, "h": h, "mean": 0.0, "distinct": 0}
    bpp = 4 if ctype == 6 else 3
    stride = w * bpp
    try:
        data = zlib.decompress(bytes(idat))
    except zlib.error:
        return None
    prev = bytearray(stride)
    colours: set[int] = set()
    total = 0
    count = 0
    step = max(1, w // 160)  # sample columns: enough for a colour census
    for y in range(h):
        off = y * (stride + 1)
        if off + stride + 1 > len(data):
            break
        ftype = data[off]
        line = bytearray(data[off + 1:off + 1 + stride])
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        prev = line
        if y % 4:
            continue
        for x in range(0, w, step):
            i = x * bpp
            r_, g_, b_ = line[i], line[i + 1], line[i + 2]
            total += (r_ * 299 + g_ * 587 + b_ * 114) // 1000
            count += 1
            colours.add((r_ >> 3) << 10 | (g_ >> 3) << 5 | (b_ >> 3))
    return {"w": w, "h": h, "mean": (total / count) if count else 0.0, "distinct": len(colours)}


# ------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-python", action="store_true", help="reuse the existing runtime/")
    ap.add_argument("--skip-export", action="store_true", help="reuse the existing Thermobox.exe")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.time()
    DIST.mkdir(parents=True, exist_ok=True)
    if not args.skip_export or not (OUT / "Thermobox.exe").exists():
        # --skip-export only reuses an exe that is already there; a missing one
        # is always exported (otherwise the build would ship a stale/missing pck).
        export_godot()
    if not args.skip_python:
        build_python_runtime()
    elif not (OUT / "runtime" / "python.exe").exists():
        raise SystemExit("--skip-python but dist/Thermobox/runtime/python.exe is missing")
    copy_server()
    write_readme()

    sizes = {
        "Thermobox.exe": (OUT / "Thermobox.exe").stat().st_size,
        "runtime": int(dir_size_mb(OUT / "runtime") * 1048576),
        "total": int(dir_size_mb(OUT) * 1048576),
    }
    log("sizes: " + ", ".join(f"{k}={v / 1048576:.1f} MB" for k, v in sizes.items()))

    if not args.no_zip:
        if ZIP_PATH.exists():
            ZIP_PATH.unlink()
        with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in OUT.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(OUT.parent))
        log(f"zip: {ZIP_PATH} ({ZIP_PATH.stat().st_size / 1048576:.1f} MB)")

    (DIST / "build_info.json").write_text(json.dumps({
        "godot": GODOT_VERSION,
        "python": PY_VERSION,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "sizes_bytes": sizes,
        "zip_bytes": ZIP_PATH.stat().st_size if ZIP_PATH.exists() else None,
        "seconds": round(time.time() - t0, 1),
    }, indent=2), encoding="utf-8")

    if args.verify:
        if not verify():
            log("VERIFY FAILED")
            return 1
        log("VERIFY OK")
    log(f"done in {time.time() - t0:.0f}s -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
