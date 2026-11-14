#!/usr/bin/env python3
"""W17 - wire the W15 shell into the running game (patches from W15_report.md §3-§4).

W15 built the menu, pause menu, settings, saves and the Windows release, but was
not allowed to edit other people's files, so:

  * the exported build could not find its own Python server (already fixed in
    BridgeClient.gd - this script only verifies it),
  * Observer.gd never read the world chosen in the menu and had no pause menu,
  * ObserverCamera.gd ignored the camera-sensitivity setting,
  * scripts/godot_server.py had no --preset, so "Reference world" duplicated the
    preset's seed in GDScript.

Every replacement is anchored on an exact string and asserted to occur exactly
once, so a silent no-op is impossible. The apply is all-or-nothing: if any anchor
fails, no file is written at all (a half-applied Observer.gd would reference a
PauseMenu class that does not exist yet). Originals are kept as <file>.w17.bak.

    python scripts/apply_w17.py            # apply
    python scripts/apply_w17.py --check    # report only, change nothing
    python scripts/apply_w17.py --revert   # restore the .w17.bak copies
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

OBSERVER = "godot/scripts/observer/Observer.gd"
CAMERA = "godot/scripts/observer/ObserverCamera.gd"
PAUSE = "godot/scripts/menu/PauseMenu.gd"
SERVER = "scripts/godot_server.py"
BRIDGE_CLIENT = "godot/scripts/BridgeClient.gd"

# ---------------------------------------------------------------- new GDScript

PAUSE_METHODS = (
    "func _open_pause() -> void:\n"
    "\tif _pause_menu != null:\n"
    "\t\treturn\n"
    "\t_speed_idx = 0  # pause = stop stepping the simulation\n"
    "\t_pause_menu = load(\"res://scenes/PauseMenu.tscn\").instantiate() as PauseMenu\n"
    "\t_pause_menu.bridge = bridge\n"
    "\t_pause_menu.resumed.connect(_on_pause_resumed)\n"
    "\tadd_child(_pause_menu)\n"
    "\n"
    "\n"
    "func _on_pause_resumed() -> void:\n"
    "\t_pause_menu = null\n"
    "\t_speed_idx = 1\n"
    "\n"
    "\n"
    "func reload_world_from_bridge() -> void:\n"
    "\t# After the `load` RPC the server has replaced its session: re-read the\n"
    "\t# world exactly as on first connect.\n"
    "\t_world_ready = false\n"
    "\t_events_cursor = 0\n"
    "\t_on_bridge_connected()\n"
    "\n"
    "\n"
)

# ---------------------------------------------------------------- patch table
# Each entry: file, name, old, new, marker (substring proving it is applied).
# `marker` must be unique to that patch - it is checked before `old` is looked
# for, so a marker that another patch also introduces would silently skip this one.

PATCHES: list[dict[str, str]] = [
    # --- PauseMenu.gd: a class name, so Observer can hold a typed reference.
    {
        "file": PAUSE,
        "name": "PauseMenu: class_name",
        "old": "extends CanvasLayer\n",
        "new": "class_name PauseMenu\nextends CanvasLayer\n",
        "marker": "class_name PauseMenu",
    },
    # --- Observer.gd: world chosen in the menu reaches the bridge.
    {
        "file": OBSERVER,
        "name": "Observer: world params from the menu",
        "old": "\tbridge.start_bridge()\n\n\nfunc _exit_tree() -> void:",
        "new": (
            "\tif GameConfig.pending_world:\n"
            "\t\tif not GameConfig.load_path.is_empty():\n"
            "\t\t\tbridge.auto_launch_server = true\n"
            "\t\telse:\n"
            "\t\t\tbridge.world_seed = GameConfig.seed\n"
            "\t\t\tbridge.world_size = GameConfig.world_size\n"
            "\t\tGameConfig.pending_world = false\n"
            "\tbridge.start_bridge()\n\n\nfunc _exit_tree() -> void:"
        ),
        "marker": "GameConfig.pending_world:",
    },
    # --- Observer.gd: pause-menu field.
    {
        "file": OBSERVER,
        "name": "Observer: _pause_menu field",
        "old": "var _events_cursor: int = 0\n",
        "new": "var _events_cursor: int = 0\nvar _pause_menu: PauseMenu = null\n",
        "marker": "var _pause_menu: PauseMenu = null",
    },
    # --- Observer.gd: pause / reload methods.
    {
        "file": OBSERVER,
        "name": "Observer: _open_pause / reload_world_from_bridge",
        "old": "func _exit_tree() -> void:\n\tbridge.close_bridge()",
        "new": PAUSE_METHODS + "func _exit_tree() -> void:\n\tbridge.close_bridge()",
        "marker": "func _on_pause_resumed() -> void:",
    },
    # --- Observer.gd: Esc opens the pause menu.
    {
        "file": OBSERVER,
        "name": "Observer: Esc -> pause menu",
        "old": (
            "\t\t\tif ke.keycode == KEY_ESCAPE:\n"
            "\t\t\t\tif _camera.is_following():\n"
            "\t\t\t\t\t_camera.stop_follow()\n"
            "\t\t\t\telse:\n"
            "\t\t\t\t\t_hud.hide_agent_card()\n"
            "\t\t\t\t\t_selected_agent_id = -1\n"
            "\t\t\t\t\t_agents.set_selected_agent(-1)\n"
        ),
        "new": (
            "\t\t\tif ke.keycode == KEY_ESCAPE:\n"
            "\t\t\t\tif _pause_menu != null:\n"
            "\t\t\t\t\t_pause_menu.queue_free()\n"
            "\t\t\t\t\t_pause_menu = null\n"
            "\t\t\t\t\t_speed_idx = 1\n"
            "\t\t\t\telif _camera.is_following():\n"
            "\t\t\t\t\t_camera.stop_follow()\n"
            "\t\t\t\telif _hud.is_modal_open():\n"
            "\t\t\t\t\t_hud.hide_agent_card()\n"
            "\t\t\t\t\t_selected_agent_id = -1\n"
            "\t\t\t\t\t_agents.set_selected_agent(-1)\n"
            "\t\t\t\telse:\n"
            "\t\t\t\t\t_open_pause()\n"
        ),
        "marker": "elif _hud.is_modal_open():",
    },
    # --- Observer.gd: group for call_group("observer", ...) from PauseMenu.
    {
        "file": OBSERVER,
        "name": "Observer: add_to_group(\"observer\")",
        "old": "\ttheme = ThemeHelper.build_app_theme()\n",
        "new": "\ttheme = ThemeHelper.build_app_theme()\n\tadd_to_group(\"observer\")\n",
        "marker": "add_to_group(\"observer\")",
    },
    # --- Observer.gd: render scale from settings.
    {
        "file": OBSERVER,
        "name": "Observer: render_viewport group + render scale",
        "old": "\tvp_container.gui_input.connect(_on_viewport_gui_input)\n",
        "new": (
            "\tvp_container.gui_input.connect(_on_viewport_gui_input)\n"
            "\t_subviewport.add_to_group(\"render_viewport\")\n"
            "\tGameConfig.apply_render_scale()\n"
        ),
        "marker": "add_to_group(\"render_viewport\")",
    },
    # --- ObserverCamera.gd: camera sensitivity from settings.
    {
        "file": CAMERA,
        "name": "ObserverCamera: pan speed * sensitivity",
        "old": "\t\tvar speed: float = maxf(18.0, _cur_dist * 0.85)\n",
        "new": "\t\tvar speed: float = maxf(18.0, _cur_dist * 0.85) * GameConfig.camera_sensitivity\n",
        "marker": "* GameConfig.camera_sensitivity\n",
    },
    {
        "file": CAMERA,
        "name": "ObserverCamera: Q/E yaw * sensitivity",
        "old": (
            "\tif Input.is_key_pressed(KEY_Q):\n"
            "\t\t_target_yaw += 1.4 * delta\n"
            "\tif Input.is_key_pressed(KEY_E):\n"
            "\t\t_target_yaw -= 1.4 * delta\n"
        ),
        "new": (
            "\tif Input.is_key_pressed(KEY_Q):\n"
            "\t\t_target_yaw += 1.4 * delta * GameConfig.camera_sensitivity\n"
            "\tif Input.is_key_pressed(KEY_E):\n"
            "\t\t_target_yaw -= 1.4 * delta * GameConfig.camera_sensitivity\n"
        ),
        "marker": "_target_yaw += 1.4 * delta * GameConfig.camera_sensitivity",
    },
    # --- godot_server.py: --preset <name> from thermobox/presets.py.
    {
        "file": SERVER,
        "name": "server: --preset argument",
        "old": (
            '    p.add_argument("--load", type=Path, default=None, '
            'help="Load checkpoint .npz instead of creating new world")\n'
        ),
        "new": (
            '    p.add_argument("--load", type=Path, default=None, '
            'help="Load checkpoint .npz instead of creating new world")\n'
            '    p.add_argument(\n'
            '        "--preset",\n'
            '        default=None,\n'
            '        help="Named world preset from thermobox/presets.py (overrides --seed/--size/--flags)",\n'
            '    )\n'
        ),
        "marker": '"--preset",',
    },
    {
        "file": SERVER,
        "name": "server: apply --preset before creating the world",
        "old": "    args = build_parser().parse_args(argv)\n    if args.load is not None:\n",
        "new": (
            "    args = build_parser().parse_args(argv)\n"
            "    if args.preset:\n"
            "        from thermobox.presets import preset_args\n"
            "\n"
            "        pa = preset_args(args.preset)\n"
            "        args.seed = int(pa[\"seed\"])\n"
            "        args.size = str(pa[\"size\"])\n"
            "        args.flags = \",\".join(pa[\"flags\"])\n"
            "    if args.load is not None:\n"
        ),
        "marker": "pa = preset_args(args.preset)",
    },
]


# ---------------------------------------------------------------- file helpers

def read_text(path: Path) -> tuple[str, str, bool]:
    """Return (text with \\n newlines, newline sequence, had_bom)."""
    raw = path.read_bytes()
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), newline, had_bom


def write_text(path: Path, text: str, newline: str, had_bom: bool) -> None:
    out = text.replace("\n", newline)
    data = out.encode("utf-8")
    if had_bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Apply the W17 shell-integration patches")
    ap.add_argument("--check", action="store_true", help="report only, change nothing")
    ap.add_argument("--revert", action="store_true", help="restore the .w17.bak copies")
    args = ap.parse_args(argv)

    if args.revert:
        restored = 0
        for rel in sorted({p["file"] for p in PATCHES}):
            path = ROOT / rel
            bak = path.with_suffix(path.suffix + ".w17.bak")
            if bak.exists():
                path.write_bytes(bak.read_bytes())
                print(f"reverted {rel}")
                restored += 1
            else:
                print(f"no backup for {rel}")
        print(f"REVERT {'OK' if restored else 'NOTHING'} ({restored} file(s))")
        return 0

    # Group patches per file so each file is read and written once.
    by_file: dict[str, list[dict[str, str]]] = {}
    for p in PATCHES:
        by_file.setdefault(p["file"], []).append(p)

    failures: list[str] = []
    applied = 0
    skipped = 0
    staged: list[tuple[Path, str, str, bool]] = []

    for rel, patches in by_file.items():
        path = ROOT / rel
        if not path.exists():
            failures.append(f"{rel}: file not found")
            continue
        text, newline, had_bom = read_text(path)
        original = text
        for p in patches:
            if p["marker"] in text:
                print(f"  already applied: {p['name']}")
                skipped += 1
                continue
            count = text.count(p["old"])
            if count != 1:
                failures.append(
                    f"{rel}: anchor for '{p['name']}' occurs {count} times (expected 1)"
                )
                continue
            text = text.replace(p["old"], p["new"], 1)
            print(f"  patched: {p['name']}")
            applied += 1
        if text != original:
            staged.append((path, text, newline, had_bom))

    # BridgeClient.gd was patched separately (W15 §2); verify, do not touch.
    bc = ROOT / BRIDGE_CLIENT
    if bc.exists():
        bc_text = bc.read_text(encoding="utf-8", errors="replace")
        ok = "GameConfig.python_exe_path()" in bc_text and "GameConfig.server_script_path()" in bc_text
        print(f"  BridgeClient.gd release paths: {'OK' if ok else 'MISSING - apply W15 §2'}")
        if not ok:
            failures.append(f"{BRIDGE_CLIENT}: release paths not patched (W15 §2)")
    else:
        failures.append(f"{BRIDGE_CLIENT}: file not found")

    print()
    print(f"applied={applied} already={skipped} failures={len(failures)}"
          + (" (check only, nothing written)" if args.check else ""))
    for f in failures:
        print(f"  FAIL {f}")

    if failures:
        print("NOTHING WRITTEN - fix the anchors above first (the apply is all-or-nothing).")
        return 1

    if not args.check:
        for path, text, newline, had_bom in staged:
            bak = path.with_suffix(path.suffix + ".w17.bak")
            if not bak.exists():
                bak.write_bytes(path.read_bytes())
            write_text(path, text, newline, had_bom)
            print(f"  wrote {path.relative_to(ROOT)}")

    print("W17_PATCHES_OK")
    print("Next: godot --headless --path godot --script res://scripts/SmokeTest.gd")
    print("      godot --headless --path godot --script res://scripts/menu/MenuSmoke.gd")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
