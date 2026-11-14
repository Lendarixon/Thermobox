class_name BridgeClient
extends Node

signal connected
signal disconnected
signal rpc_error(message: String)
signal rpc_reply(req_id: int, cmd: String, response: Dictionary)

@export var host: String = "127.0.0.1"
@export var port: int = 18765
@export var world_seed: int = 1
@export var world_size: String = "small"
@export var auto_launch_server: bool = true

var _peer := StreamPeerTCP.new()
var _pid: int = -1
var _next_id: int = 1
var _pending: Dictionary = {}
var _rx_buf: String = ""
var _connecting: bool = false
var _is_ready: bool = false
var _connect_elapsed: float = 0.0
var _retry_elapsed: float = 0.0
var _connect_timeout: float = 20.0


func start_bridge() -> int:
	close_bridge()
	_parse_cmdline_overrides()
	if auto_launch_server:
		_pid = _spawn_server()
		if _pid <= 0:
			rpc_error.emit("Failed to launch scripts/godot_server.py")
			return -1
	_rx_buf = ""
	_is_ready = false
	_connecting = true
	_connect_elapsed = 0.0
	_retry_elapsed = 0.0
	_peer.connect_to_host(host, port)
	return _pid


func _parse_cmdline_overrides() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--port="):
			port = int(arg.substr(7))
		elif arg.begins_with("--seed="):
			world_seed = int(arg.substr(7))
		elif arg.begins_with("--size="):
			world_size = arg.substr(7)
		elif arg == "--no-spawn":
			auto_launch_server = false


func _spawn_server() -> int:
	# Paths come from GameConfig: in an exported build the Python runtime and the
	# server live next to the executable (runtime/python.exe,
	# runtime/server/scripts/godot_server.py), while in the repository they are
	# venv/Scripts/python.exe and scripts/godot_server.py. res:// is inside the
	# .pck in a release, so it cannot be used to locate either.
	var gc := _gc()
	var repo := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/").get_base_dir()
	var python_exe: String = gc.python_exe_path() if gc != null else repo.path_join("venv/Scripts/python.exe")
	var server_py: String = gc.server_script_path() if gc != null else repo.path_join("scripts/godot_server.py")
	if not FileAccess.file_exists(server_py):
		push_error("Missing server script: " + server_py)
		return -1
	var args := PackedStringArray([
		"-B",
		server_py,
		"--seed", str(world_seed),
		"--size", world_size,
		"--mode", "tcp",
		"--host", host,
		"--port", str(port),
	])
	if gc != null:
		args.append_array(gc.server_extra_args())
	return OS.create_process(python_exe, args, false)


func is_bridge_ready() -> bool:
	return _is_ready


## Diagnostics: print RPC replies whose parse+callback block the frame > 15 ms.
var perf_log: bool = false


func request(cmd: String, params: Dictionary = {}, callback: Callable = Callable()) -> int:
	if not _is_ready:
		rpc_error.emit("Bridge not connected for command: " + cmd)
		return -1
	var req_id := _next_id
	_next_id += 1
	var payload := params.duplicate()
	payload["id"] = req_id
	payload["cmd"] = cmd
	var wire := JSON.stringify(payload) + "\n"
	var err := _peer.put_data(wire.to_utf8_buffer())
	if err != OK:
		rpc_error.emit("Socket write error (%d) on cmd=%s" % [err, cmd])
		return -1
	_pending[req_id] = {"cmd": cmd, "cb": callback}
	return req_id


func poll_once(delta: float) -> void:
	_peer.poll()
	var st := _peer.get_status()
	if _connecting:
		_connect_elapsed += delta
		if st == StreamPeerTCP.STATUS_CONNECTED:
			_connecting = false
			_is_ready = true
			connected.emit()
		elif st == StreamPeerTCP.STATUS_ERROR or st == StreamPeerTCP.STATUS_NONE:
			_retry_elapsed += delta
			if _connect_elapsed >= _connect_timeout:
				_connecting = false
				rpc_error.emit("Timed out connecting to godot_server on %s:%d" % [host, port])
				return
			if _retry_elapsed >= 0.15:
				_retry_elapsed = 0.0
				_peer.disconnect_from_host()
				_peer.connect_to_host(host, port)
		return

	if st != StreamPeerTCP.STATUS_CONNECTED:
		if _is_ready:
			_is_ready = false
			disconnected.emit()
		return

	var avail := _peer.get_available_bytes()
	if avail > 0:
		var got := _peer.get_partial_data(avail)
		var err: int = got[0]
		var bytes: PackedByteArray = got[1]
		if err == OK and bytes.size() > 0:
			_rx_buf += bytes.get_string_from_utf8()
			_drain_lines()


func _process(delta: float) -> void:
	poll_once(delta)


func _drain_lines() -> void:
	while true:
		var nl := _rx_buf.find("\n")
		if nl < 0:
			break
		var line := _rx_buf.substr(0, nl).strip_edges()
		_rx_buf = _rx_buf.substr(nl + 1)
		if line.is_empty():
			continue
		var t_parse: int = Time.get_ticks_usec()
		var parsed: Variant = JSON.parse_string(line)
		t_parse = Time.get_ticks_usec() - t_parse
		if typeof(parsed) != TYPE_DICTIONARY:
			rpc_error.emit("Invalid JSON line from server")
			continue
		var resp: Dictionary = parsed
		var req_id := int(resp.get("id", -1))
		var cmd := ""
		var cb := Callable()
		if _pending.has(req_id):
			var info: Dictionary = _pending[req_id]
			cmd = String(info.get("cmd", ""))
			cb = info.get("cb", Callable())
			_pending.erase(req_id)
		if not bool(resp.get("ok", false)):
			var err_msg := String(resp.get("error", "Unknown RPC error"))
			rpc_error.emit("%s failed: %s" % [cmd, err_msg])
		var t_cb: int = Time.get_ticks_usec()
		if cb.is_valid():
			cb.call(resp)
		t_cb = Time.get_ticks_usec() - t_cb
		if perf_log and (t_cb + t_parse) > 15000:
			print("PERF slow_rpc %s parse=%dms cb=%dms bytes=%d" % [cmd, t_parse / 1000, t_cb / 1000, line.length()])
		rpc_reply.emit(req_id, cmd, resp)


func close_bridge() -> void:
	if _is_ready:
		var wire := JSON.stringify({"id": _next_id, "cmd": "quit"}) + "\n"
		_peer.put_data(wire.to_utf8_buffer())
	_peer.disconnect_from_host()
	_is_ready = false
	_connecting = false
	_pending.clear()
	if _pid > 0:
		OS.kill(_pid)
		_pid = -1


func _exit_tree() -> void:
	close_bridge()


## Autoload lookup at run time: headless `--script` runs have no autoloads,
## so the GameConfig identifier must not be referenced at compile time.
func _gc() -> Node:
	var ml := Engine.get_main_loop() as SceneTree
	return ml.root.get_node_or_null("GameConfig") if ml != null else null
