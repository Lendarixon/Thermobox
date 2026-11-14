extends SceneTree

## W11 headless UI harness: builds the Observer HUD with synthetic payloads
## shaped exactly like the bridge RPCs (status / overworld / events_since /
## agents_all / agent), exercises every panel, and prints W11_UI_OK or
## W11_UI_FAIL. No bridge, no window: pure layout + formatting verification.

var _fail: String = ""


func _initialize() -> void:
	var hud: ObserverHUD = ObserverHUD.new()
	get_root().add_child(hud)
	await process_frame

	hud.update_status({
		"tick": 40, "day": 1, "hour": 16, "season_phase": 0.011,
		"alive": 94, "births": 2, "deaths": 9, "max_generation": 2,
	})
	hud.set_overworld(_fake_overworld())
	hud.ingest_events(_fake_events())
	hud.ingest_events(_fake_events()) # idempotency check
	await process_frame

	var feed: ObserverEventFeed = hud.find_child("ObserverEventFeed", true, false) as ObserverEventFeed
	_check(feed != null, "feed node present")
	if feed != null:
		_check(feed.letter_count() == 5, "feed dedupe: 5 letters, got %d" % feed.letter_count())

	hud.show_agent_loading({"id": 14, "data": {"gen": 2, "act": "harvest", "limiting": "P", "parents": [9]}})
	hud.show_agent_details(_fake_agent())
	hud.set_children([21, 22])
	await process_frame

	var card: ObserverAgentCard = hud.find_child("ObserverAgentCard", true, false) as ObserverAgentCard
	_check(card != null, "card node present")
	if card != null:
		_check(card.visible, "card visible after details")
		var txt: RichTextLabel = _find_rich(card)
		_check(txt != null and txt.text.contains("P"), "card shows limiting element")
		_check(txt != null and txt.text.contains("age:") == false, "card text built")

	# Causal tooltips must be populated from bridge fields, not invented.
	var tips: Dictionary = ObserverFormat.trpg_tooltips(_fake_agent())
	_check(tips.has("VIT") and String(tips["VIT"]).contains("Liebig"), "VIT tooltip explains phi")
	_check(tips.has("STA") and String(tips["STA"]).contains("BMR"), "STA tooltip explains energy")
	_check(String(tips.get("VIT", "")).contains("68.4") or String(tips.get("VIT", "")).contains("41.0"), "VIT tooltip carries kg")
	_check(ObserverFormat.reserve_hours(_fake_agent()["si"]) != null, "reserve hours derivable")
	_check(ObserverFormat.body_rows(_fake_agent()).size() == 6, "body rows from body_ratios")
	_check(ObserverFormat.clock(50, 24) == "D2 02:00", "clock format")

	var chron: ObserverChronicle = hud.find_child("ObserverChronicle", true, false) as ObserverChronicle
	_check(chron != null and chron.event_count() == 5, "chronicle holds 5 events")

	hud.toggle_map()
	await process_frame
	var map: ObserverMapModal = hud.find_child("ObserverMapModal", true, false) as ObserverMapModal
	_check(map != null and map.visible, "map opens")
	if map != null:
		for lens: String in ObserverMapModal.LENSES:
			map.set_lens(lens)
			await process_frame
		_check(map.get_lens() == ObserverMapModal.LENS_ELEV, "lens switching works")
	hud.toggle_chronicle()
	await process_frame
	_check(chron != null and chron.visible and (map == null or not map.visible), "chronicle opens, map closes")

	hud.show_welcome_if_needed()
	await process_frame
	var welcome: ObserverWelcome = hud.find_child("ObserverWelcome", true, false) as ObserverWelcome
	_check(welcome != null and welcome.visible, "welcome card shows")

	# Localisation switch must not break layout.
	Loc.set_lang("ru")
	hud.refresh_labels()
	await process_frame
	Loc.set_lang("en")
	hud.refresh_labels()
	await process_frame

	if _fail.is_empty():
		print("W11_UI_OK feed=%d chron=%d" % [feed.letter_count() if feed else -1, chron.event_count() if chron else -1])
		quit(0)
	else:
		printerr("W11_UI_FAIL: " + _fail)
		quit(1)


func _check(cond: bool, what: String) -> void:
	if not cond and _fail.is_empty():
		_fail = what


func _find_rich(node: Node) -> RichTextLabel:
	if node is RichTextLabel:
		return node as RichTextLabel
	for c: Node in node.get_children():
		var r: RichTextLabel = _find_rich(c)
		if r != null:
			return r
	return null


func _fake_overworld() -> Dictionary:
	var w: int = 8
	var h: int = 8
	var temp: Array = []
	var bio: Array = []
	var dens: Array = []
	var elev: Array = []
	var zones: Array = []
	for y: int in range(h):
		var tr: Array = []
		var br: Array = []
		var dr: Array = []
		var er: Array = []
		var zr: Array = []
		for x: int in range(w):
			tr.append(250.0 + float(x) * 6.0)
			br.append(float(x * y) * 10.0)
			dr.append((x + y) % 3)
			er.append(float(x) / float(w))
			zr.append(4)
		temp.append(tr)
		bio.append(br)
		dens.append(dr)
		elev.append(er)
		zones.append(zr)
	return {
		"width": w, "height": h,
		"zone_names": ["ocean", "ice", "tundra", "taiga", "temperate_forest", "grassland"],
		"terrain": {"temperature_K": temp, "elevation": elev, "zone_label": zones},
		"bio_total": bio,
		"agent_density": dens,
		"agents": [
			{"id": 14, "x": 3, "y": 4, "generation": 2, "limiting": "P", "phi": 0.71},
			{"id": 15, "x": 3, "y": 4, "generation": 0, "limiting": "N", "phi": 0.95},
		],
	}


func _fake_events() -> Array:
	return [
		{"tick": 33, "type": "birth", "agent": 12, "parents": [7], "gen": 2, "cx": 3, "cy": 4, "x_m": 3500.0, "z_m": 4500.0},
		{"tick": 35, "type": "trade", "who": [12, 15], "what": [3, 9], "formulas": ["H2O", "CO2"], "how_much": [1.5, 0.25], "cx": 3, "cy": 4, "x_m": 3500.0, "z_m": 4500.0},
		{"tick": 36, "type": "gen_record", "agent": 12, "parents": [7], "gen": 2, "cx": 3, "cy": 4, "x_m": 3500.0, "z_m": 4500.0},
		{"tick": 38, "type": "death", "agent": 9, "cause": "P_deficit", "cx": 2, "cy": 5, "x_m": 2500.0, "z_m": 5500.0},
		{"tick": 40, "type": "birth", "agent": 14, "parents": [9, 7], "gen": 2, "cx": 3, "cy": 4, "x_m": 3500.0, "z_m": 4500.0},
	]


func _fake_agent() -> Dictionary:
	return {
		"id": 14, "generation": 2, "parent": 9, "last_action_name": "harvest",
		"si": {
			"age_ticks": 96, "ticks_per_day": 24,
			"elemental_mass_kg": 68.4, "dry_mass_kg": 41.0, "water_mass_kg": 27.4,
			"phi": 0.71, "limiting_element": "P",
			"body_ratios": {"C": 0.98, "H": 0.91, "N": 0.84, "O": 0.99, "P": 0.71, "S": 0.88},
			"energy_kJ": 420.0, "energy_cap_kJ": 500.0, "bmr_kJ_per_day": 1800.0,
			"walk_cost_kJ_per_km": 12.0,
		},
		"trpg": {
			"VIT": {"score": 91, "scale": 128, "raw": 68.4, "unit": "kg", "label": "structural_vitality", "text": "91/128 # 68.4 kg"},
			"STA": {"score": 107, "scale": 128, "raw": 420.0, "unit": "kJ", "label": "energy_store", "text": "107/128 # 420 kJ"},
			"STR": {"score": 64, "scale": 128, "raw": 0.5, "unit": "", "label": "strength", "text": "64/128 # 0.5"},
			"MET": {"score": 70, "scale": 128, "raw": 0.55, "unit": "", "label": "metabolism", "text": "70/128 # 0.55"},
		},
	}
