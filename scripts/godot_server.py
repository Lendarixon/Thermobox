"""Headless newline-delimited JSON IPC server bridging Thermobox Sim to Godot 4.

Usage:
  venv\\Scripts\\python.exe -B scripts/godot_server.py --seed 1 --size small --mode stdio
  venv\\Scripts\\python.exe -B scripts/godot_server.py --seed 1 --size small --mode tcp --port 8765
"""
from __future__ import annotations

import argparse
import json
import os
import time
import socketserver
import sys
from pathlib import Path
from typing import TextIO

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from thermobox.godot_bridge import WorldSession


def handle_stream(session: WorldSession, instream: TextIO, outstream: TextIO) -> int:
    """Serve newline-delimited JSON RPC requests from `instream` to `outstream`."""
    for raw in instream:
        line = raw.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
            req_id = req.get("id")
            if str(req.get("cmd", "")).strip().lower() == "quit":
                resp = {"ok": True, "quit": True}
                if req_id is not None:
                    resp["id"] = req_id
                outstream.write(json.dumps(resp, allow_nan=False) + "\n")
                outstream.flush()
                return 0
            _t0 = time.perf_counter()
            resp = session.rpc(req)
        except Exception as exc:
            resp = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if req_id is not None:
            resp["id"] = req_id
        wire = json.dumps(resp, allow_nan=False) + "\n"
        outstream.write(wire)
        outstream.flush()
        if os.environ.get("THERMOBOX_PERF"):
            _dt = time.perf_counter() - _t0 if "_t0" in locals() else 0.0
            _cmd = req.get("cmd") if isinstance(req, dict) else "?"
            print(f"PERF rpc {_cmd} {_dt * 1000:.0f}ms {len(wire)}B", file=sys.stderr, flush=True)
    return 0


def serve_tcp(session: WorldSession, host: str, port: int) -> None:
    """Serve single-session JSON-lines RPC over localhost TCP."""

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            import io

            instream = io.TextIOWrapper(self.rfile, encoding="utf-8")
            outstream = io.TextIOWrapper(self.wfile, encoding="utf-8", write_through=True)
            handle_stream(session, instream, outstream)

    class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
        allow_reuse_address = True

    with Server((host, port), Handler) as srv:
        srv.serve_forever()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Thermobox JSON-RPC bridge server for Godot 4")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--size", default="small")
    p.add_argument("--agents", type=int, default=None)
    p.add_argument(
        "--flags",
        default="matter_effects,modifiers",
        help="Comma-separated simulation feature flags, e.g. matter_effects,modifiers,blocks (default: matter_effects,modifiers)",
    )
    p.add_argument("--load", type=Path, default=None, help="Load checkpoint .npz instead of creating new world")
    p.add_argument(
        "--preset",
        default=None,
        help="Named world preset from thermobox/presets.py (overrides --seed/--size/--flags)",
    )
    p.add_argument("--no-player", action="store_true")
    p.add_argument("--sandbox", action="store_true", help="Unlimited Steward Energy sandbox mode")
    p.add_argument("--log", type=Path, default=None, help="Append stderr (tracebacks) to this file")
    p.add_argument("--mode", choices=["stdio", "tcp"], default="stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.log is not None:
        # Spawned by the client without pipes: send tracebacks/prints to a file the
        # player can find (the client passes user://logs/server.log).
        args.log.parent.mkdir(parents=True, exist_ok=True)
        _log_fh = open(args.log, "a", encoding="utf-8", buffering=1)
        sys.stderr = _log_fh
        print(f"--- godot_server start argv={sys.argv[1:]}", file=_log_fh)
    if args.preset:
        from thermobox.presets import preset_args

        pa = preset_args(args.preset)
        args.seed = int(pa["seed"])
        args.size = str(pa["size"])
        # A preset fixes the world; the agent mode (blocks) is the observer's choice on top.
        extra = [t for t in str(args.flags or "").split(",") if t.strip() == "blocks"]
        args.flags = ",".join(list(pa["flags"]) + extra)
    if args.load is not None:
        session = WorldSession.load(args.load)
        if args.sandbox:
            session.sandbox_mode = True
    else:
        flags = args.flags
        tokens = [t.strip() for t in str(flags).split(",") if t.strip()]
        if "diurnal" not in tokens and "no_diurnal" not in tokens:
            tokens.append("diurnal")
        if "climate" not in tokens and "no_climate" not in tokens:
            tokens.append("climate")
        # "no_<flag>" only suppresses a default above; it is not a sim flag.
        tokens = [t for t in tokens if not t.startswith("no_")]
        session = WorldSession.create(
            seed=args.seed,
            size=args.size,
            agents=args.agents,
            with_player=not args.no_player,
            flags=",".join(tokens),
            sandbox=bool(args.sandbox),
        )
    if args.mode == "stdio":
        return handle_stream(session, sys.stdin, sys.stdout)
    serve_tcp(session, args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
