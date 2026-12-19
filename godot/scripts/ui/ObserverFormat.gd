class_name ObserverFormat
extends RefCounted

## Pure formatting / derivation helpers shared by the Observer UI (HUD, feed,
## chronicle, map, agent card).
##
## HARD RULE (TEAM_BRIEF): nothing here invents physics. Every number either
## comes verbatim from a bridge payload or is an exact algebraic re-arrangement
## of bridge numbers (documented at each function). No tuned thresholds, no
## "type -> property" tables. The only literal in this file is the display
## precision of `%.Nf`, which is not a physical constant.
##
## The single exception is `world_hour_angle_deg()`, which is flagged in its
## docstring and in the W11 report: the bridge sends `season_phase` but not the
## planet's `day_length_h`, so a sidereal hour angle cannot be derived in the
## client. It is only used to place a "now" needle on the season ring.


## Compact, unit-aware number: 3 significant digits below 1000, scientific above.
static func num(v: float) -> String:
	if not is_finite(v):
		return "—"
	var av: float = absf(v)
	if av >= 1.0e5 or (av > 0.0 and av < 1.0e-3):
		return ThemeHelper.fmt_sci(v)
	if av >= 1000.0:
		return "%.0f" % v
	if av >= 100.0:
		return "%.1f" % v
	if av >= 10.0:
		return "%.2f" % v
	return "%.3f" % v


static func num_unit(v: float, unit: String) -> String:
	if unit.is_empty():
		return num(v)
	return "%s %s" % [num(v), unit]


## SI-prefixed energy string from Joules (pure metric prefixes 10^3..10^12).
static func energy_unit(j: float) -> String:
	if not is_finite(j):
		return "—"
	var aj: float = absf(j)
	if aj >= 1.0e12:
		return "%.1f %s" % [j / 1.0e12, Loc.t("obs_unit_TJ")]
	if aj >= 1.0e9:
		return "%.1f %s" % [j / 1.0e9, Loc.t("obs_unit_GJ")]
	if aj >= 1.0e6:
		return "%.1f %s" % [j / 1.0e6, Loc.t("obs_unit_MJ")]
	if aj >= 1.0e3:
		return "%.1f %s" % [j / 1.0e3, Loc.t("obs_unit_kJ")]
	return "%s %s" % [num(j), Loc.t("obs_unit_J")]


## "D3 07:00" from a tick and the simulator's ticks-per-day.
static func clock(tick: int, ticks_per_day: int) -> String:
	var tpd: int = maxi(1, ticks_per_day)
	return "D%d %02d:00" % [tick / tpd, tick % tpd]


## Season phase (0..1 of a planetary year, as sent by the bridge) -> fraction
## of the year elapsed, 0..100 %. Pure unit conversion.
static func season_pct(season_phase: float) -> float:
	return fposmod(season_phase, 1.0) * 100.0


## Hour angle for the season ring needle.
##
## ⚠ NOT derivable from the current bridge payload: `status`/`overworld` send
## `hour` and `season_phase` but not `day_length_h`, so the fraction of the
## rotation that has elapsed is unknown to the client. This returns the same
## fraction the Python clock uses (`hour / ticks_per_day`, see
## `WorldSession._solar_clock`), which equals the true hour angle only when
## `day_length_h == ticks_per_day`. Display-only; never feeds any physics.
static func world_hour_angle_deg(hour: int, ticks_per_day: int) -> float:
	var tpd: float = float(maxi(1, ticks_per_day))
	return 360.0 * fposmod(float(hour) / tpd, 1.0)


## Energy reserve in hours: stored energy / basal rate. Exact division of two
## bridge fields (`si.energy_kJ`, `si.bmr_kJ_per_day`); `bmr_kJ_per_day` is scaled
## by `ticks_per_day` on the bridge, so we divide by `ticks_per_day` (not 24).
static func reserve_hours(si: Dictionary, ticks_per_day: int = 0) -> Variant:
	var e: Variant = si.get("energy_kJ", null)
	var bmr_day: Variant = si.get("bmr_kJ_per_day", null)
	if e == null or bmr_day == null:
		return null
	var tpd: int = int(si.get("ticks_per_day", ticks_per_day))
	if tpd <= 0:
		return null
	var bmr_h: float = float(bmr_day) / float(tpd)
	if bmr_h <= 0.0:
		return null
	return float(e) / bmr_h


## Body elemental composition, sorted by descending body/birth ratio.
## The bridge sends the total (`si.elemental_mass_kg`) and per-element
## `si.body_ratios[sym] = body[sym] / body_birth[sym]`, but not the birth
## vector, so a per-element kg split is NOT derivable in the client without
## inventing a distribution. We therefore show the ratio (what the bridge
## sends) and the total mass, and never fabricate kg per element.
static func body_rows(agent_data: Dictionary) -> Array[Dictionary]:
	var si: Dictionary = agent_data.get("si", {}) as Dictionary
	var ratios: Dictionary = si.get("body_ratios", {}) as Dictionary
	var rows: Array[Dictionary] = []
	for sym_v: Variant in ratios.keys():
		rows.append({"sym": String(sym_v), "ratio": float(ratios[sym_v])})
	rows.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return float(a["ratio"]) > float(b["ratio"])
	)
	return rows


## TRPG axis order: use the bridge-provided `trpg_order`, or fall back to keys in `trpg`.
static func trpg_order(agent_data: Dictionary) -> Array[String]:
	var out: Array[String] = []
	var raw_order: Variant = agent_data.get("trpg_order", null)
	if raw_order is Array and not (raw_order as Array).is_empty():
		for item: Variant in (raw_order as Array):
			out.append(String(item))
		return out
	var trpg: Dictionary = agent_data.get("trpg", {}) as Dictionary
	for k: Variant in trpg.keys():
		out.append(String(k))
	return out


## Causal tooltip for one `x/128 # y` stat, built strictly from bridge fields.
## Returns "" when the bridge did not send enough data (caller shows "no data").
static func trpg_tooltip(abbr: String, entry: Dictionary, si: Dictionary) -> String:
	var raw: Variant = entry.get("raw", null)
	var unit: String = String(entry.get("unit", ""))
	var label: String = String(entry.get("label", abbr))
	if raw == null:
		return ""
	var head: String = "%s (%s): %s" % [abbr, label, String(entry.get("text", ""))]
	match abbr:
		"VIT":
			var phi: Variant = si.get("phi", null)
			var dry: Variant = si.get("dry_mass_kg", null)
			var wat: Variant = si.get("water_mass_kg", null)
			var lim: String = String(si.get("limiting_element", ""))
			if phi == null:
				return head
			var body: String = "%s = φ × health; φ = Liebig minimum of body/birth element ratios.\nφ = %.3f" % [abbr, float(phi)]
			if lim != "":
				body += " (limiting element %s)" % lim
			if dry != null and wat != null:
				body += "\nBody mass: %s dry + %s water" % [num_unit(float(dry), "kg"), num_unit(float(wat), "kg")]
			return head + "\n" + body
		"STA":
			var e: Variant = si.get("energy_kJ", null)
			var cap: Variant = si.get("energy_cap_kJ", null)
			var bmr: Variant = si.get("bmr_kJ_per_day", null)
			var hrs: Variant = reserve_hours(si)
			if e == null:
				return head
			var body2: String = "%s = stored energy / energy cap.\nStored: %s" % [abbr, num_unit(float(e), "kJ")]
			if cap != null:
				body2 += " / %s" % num_unit(float(cap), "kJ")
			if bmr != null:
				body2 += "\nBasal rate (BMR): %s" % num_unit(float(bmr), "kJ/day")
			if hrs != null:
				body2 += "\nReserve at BMR: %.1f h" % float(hrs)
			var walk: Variant = si.get("walk_cost_kJ_per_km", null)
			if walk != null:
				body2 += "\nWalk cost: %s per km" % num_unit(float(walk), "kJ")
			return head + "\n" + body2
		_:
			return head + "\nGenome axis (0..255 byte read as 0..128 scale); raw trait value %s%s." % [
				num(float(raw)), (" " + unit) if unit != "" else ""
			]


## Map of TRPG abbreviation -> causal tooltip, for one agent payload.
static func trpg_tooltips(agent_data: Dictionary) -> Dictionary:
	var si: Dictionary = agent_data.get("si", {}) as Dictionary
	var trpg: Dictionary = agent_data.get("trpg", {}) as Dictionary
	var out: Dictionary = {}
	for abbr: String in trpg_order(agent_data):
		if trpg.has(abbr):
			out[abbr] = trpg_tooltip(abbr, trpg[abbr] as Dictionary, si)
	return out


## Display name for an agent: `label (#id)` when the bridge sent a non-empty
## label, otherwise `#id`.
static func agent_ref(agent_id: int, label: String = "") -> String:
	var clean: String = label.strip_edges()
	if clean.is_empty():
		return "#%d" % agent_id
	if agent_id < 0:
		return clean
	return "%s (#%d)" % [clean, agent_id]


## Pair an array of agent IDs with an optional parallel array of labels.
static func agent_refs(ids: Array, labels: Array = [], sep: String = ", ") -> String:
	var out: Array[String] = []
	for i: int in range(ids.size()):
		var lbl: String = String(labels[i]) if i < labels.size() else ""
		out.append(agent_ref(int(ids[i]), lbl))
	return sep.join(out) if not out.is_empty() else Loc.t("obs_agent_none")


## Format one `events_since` entry (birth, death, trade, gen_record) using only
## bridge-provided labels, formulas, quantities, and optional roles/masses.
static func format_event(ev: Dictionary) -> String:
	var typ: String = String(ev.get("type", ""))
	var agent: int = int(ev.get("agent", -1))
	var label: String = String(ev.get("label", ""))
	var who_ref: String = agent_ref(agent, label)
	match typ:
		"birth":
			var parents: Array = ev.get("parents", []) as Array
			var p_labels: Array = ev.get("parent_labels", []) as Array
			var gen: int = int(ev.get("gen", 0))
			if parents.is_empty():
				return Loc.t("obs_feed_birth_noparent", [who_ref, gen])
			return Loc.t("obs_feed_birth", [who_ref, gen, agent_refs(parents, p_labels)])
		"death":
			return Loc.t("obs_feed_death", [who_ref, String(ev.get("cause", Loc.t("unknown")))])
		"trade":
			var who: Array = ev.get("who", []) as Array
			var who_labels: Array = ev.get("who_labels", []) as Array
			var sep: String = " ↔ " if who.size() == 2 else ", "
			var partners: String = agent_refs(who, who_labels, sep)
			var formulas: Array = ev.get("formulas", []) as Array
			var qty: Array = ev.get("how_much", []) as Array
			var qty_kg: Array = ev.get("how_much_kg", []) as Array
			var roles: Array = ev.get("roles", ev.get("dominant_roles", [])) as Array
			var parts: Array[String] = []
			for i: int in range(formulas.size()):
				var q_str: String = "?"
				if i < qty_kg.size() and qty_kg[i] != null:
					var kg: float = float(qty_kg[i])
					q_str = "%.2f kg" % kg if kg >= 1.0 else "%.0f g" % (kg * 1000.0)
				elif i < qty.size() and qty[i] != null:
					# `how_much` from godot_bridge.events_since is engine inventory units (not kg).
					q_str = "%s u" % num(float(qty[i]))
				var item: String = "%s %s" % [q_str, String(formulas[i])]
				if i < roles.size():
					var role_s: String = String(roles[i]).strip_edges()
					if not role_s.is_empty():
						item += " [%s]" % role_s
				parts.append(item)
			var body: String = ", ".join(parts) if not parts.is_empty() else Loc.t("obs_agent_nodata")
			return Loc.t("obs_feed_trade", [partners, body])
		"gen_record":
			return Loc.t("obs_feed_gen_record", [int(ev.get("gen", 0)), who_ref])
		"lightning":
			var cx: int = int(ev.get("cx", 0))
			var cy: int = int(ev.get("cy", 0))
			if ev.has("energy_J") and ev["energy_J"] != null:
				return Loc.t("obs_feed_lightning", [cx, cy, energy_unit(float(ev["energy_J"]))])
			return Loc.t("obs_feed_lightning_noenergy", [cx, cy])
		"fire_start":
			var cx: int = int(ev.get("cx", 0))
			var cy: int = int(ev.get("cy", 0))
			if ev.has("fuel_mol") and ev["fuel_mol"] != null:
				return Loc.t("obs_feed_fire_start", [cx, cy, num(float(ev["fuel_mol"]))])
			return Loc.t("obs_feed_fire_start_nofuel", [cx, cy])
		"fire_out":
			var cx: int = int(ev.get("cx", 0))
			var cy: int = int(ev.get("cy", 0))
			return Loc.t("obs_feed_fire_out", [cx, cy])
		"milestone":
			var mid: String = String(ev.get("milestone_id", ""))
			return Loc.t("obs_feed_milestone", [Loc.t("ms_" + mid), int(ev.get("reward", 0))])
		"steward":
			var tool_id: String = String(ev.get("tool", ""))
			return Loc.t("obs_feed_steward", [Loc.t("tool_" + tool_id), int(ev.get("cx", 0)), int(ev.get("cy", 0))])
		_:
			if typ.is_empty():
				return ""
			var msg: String = String(ev.get("text", ev.get("message", ""))).strip_edges()
			if not msg.is_empty():
				return "%s: %s" % [typ, msg]
			return "%s %s" % [typ, who_ref] if agent >= 0 else typ
