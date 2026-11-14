class_name ObserverDecision
extends RefCounted

## Human-readable explanation of one agent decision, from the `agent` RPC's
## `decision` block (thermobox/godot_bridge.py::_read_decision_trace).
##
## What the bridge sends, verbatim:
##   decision.tick            tick of the last recorded choose_body call (or null)
##   decision.chosen          {act, expected_kJ, sigma_kJ, target_cell, target_id, cid}
##   decision.candidates[]    the same shape, one entry per action considered
##   decision.reason          {limiting_element, energy_hours}
##
## What `choose_body` actually does (thermobox/decide_energy.py): it computes an
## expected value `mu` for every candidate in kJ, then picks
## `argmax(rng.normal(mu, sigma))` — a sample, not the plain maximum. So the card
## must never say "the best action was X"; it says what the agent expected from
## each option and that the choice is a draw from those distributions.
##
## This file only formats. It never fills a gap with a guess: a missing field
## becomes "no data", and `expected_kJ` is null when the world is not in SI
## energy units (the bridge then sends only `expected_engine`).

const MAX_ROWS: int = 5


## True when the bridge recorded a decision for this agent at all.
static func has_trace(decision: Dictionary) -> bool:
	if decision.is_empty():
		return false
	if decision.get("tick", null) == null:
		return false
	return decision.get("chosen", null) is Dictionary


## Rows for the candidate table, best expected value first, winner flagged.
## Each row: {act, kj (Variant), sigma_kj (Variant), chosen (bool), target (String)}
static func rows(decision: Dictionary) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var cands: Array = decision.get("candidates", []) as Array
	var chosen_idx: Variant = decision.get("chosen_idx", null)
	for k: int in range(cands.size()):
		if not (cands[k] is Dictionary):
			continue
		var c: Dictionary = cands[k] as Dictionary
		out.append({
			"act": String(c.get("act", "?")),
			"kj": c.get("expected_kJ", null),
			"sigma_kj": c.get("sigma_kJ", null),
			"chosen": chosen_idx != null and int(chosen_idx) == k,
			"target": _target_text(c),
		})
	out.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var ka: Variant = a["kj"]
		var kb: Variant = b["kj"]
		if ka == null or kb == null:
			return ka != null
		return float(ka) > float(kb)
	)
	if out.size() > MAX_ROWS:
		# Keep the winner visible even if it is not in the top MAX_ROWS.
		var keep: Array[Dictionary] = []
		for r: Dictionary in out:
			if keep.size() < MAX_ROWS or bool(r["chosen"]):
				keep.append(r)
		out = keep
	return out


## One-line verdict: what was picked and what the agent expected from it.
static func chosen_line(decision: Dictionary) -> String:
	if not has_trace(decision):
		return ""
	var chosen: Dictionary = decision.get("chosen", {}) as Dictionary
	var act: String = String(chosen.get("act", "?"))
	var kj: Variant = chosen.get("expected_kJ", null)
	if kj == null:
		return Loc.t("obs_dec_chosen_nokj", [act])
	return Loc.t("obs_dec_chosen", [act, ObserverFormat.num(float(kj))])


## Why: the limiting element and the energy reserve the trace was recorded with.
static func reason_line(decision: Dictionary) -> String:
	var reason: Dictionary = decision.get("reason", {}) as Dictionary
	if reason.is_empty():
		return ""
	var lim: String = String(reason.get("limiting_element", ""))
	var hrs: Variant = reason.get("energy_hours", null)
	if lim.is_empty() and hrs == null:
		return ""
	if hrs == null:
		return Loc.t("obs_dec_reason_lim", [lim])
	if lim.is_empty():
		return Loc.t("obs_dec_reason_hours", [float(hrs)])
	return Loc.t("obs_dec_reason_both", [lim, float(hrs)])


## Caveat that must accompany the table: the choice is a sample, not the max.
static func method_line(decision: Dictionary) -> String:
	if not has_trace(decision):
		return ""
	var tick: Variant = decision.get("tick", null)
	if tick == null:
		return ""
	return Loc.t("obs_dec_method", [int(tick)])


## BBCode block for the agent card. Empty string when there is no trace, so the
## card can fall back to the old one-line "why" text.
static func to_bbcode(decision: Dictionary) -> String:
	if not has_trace(decision):
		return ""
	var lines: Array[String] = []
	# Colour tags only: the card's RichTextLabel renders `[i]` (and any other
	# tag it does not resolve) as literal text, so emphasis comes from colour.
	lines.append("[color=#7dd3fc]%s[/color]" % Loc.t("obs_dec_title"))
	lines.append("[color=#e2e8f0]%s[/color]" % _esc(chosen_line(decision)))
	var why: String = reason_line(decision)
	if not why.is_empty():
		lines.append("[color=#fca5a5]%s[/color]" % _esc(why))
	lines.append("[color=#94a3b8]%s[/color]" % _esc(Loc.t("obs_dec_table_hdr")))
	for r: Dictionary in rows(decision):
		var act: String = String(r["act"])
		var kj_v: Variant = r["kj"]
		var sig_v: Variant = r["sigma_kj"]
		var val: String = "—" if kj_v == null else "%s kJ" % ObserverFormat.num(float(kj_v))
		var sig: String = ""
		if sig_v != null:
			sig = " ± %s" % ObserverFormat.num(float(sig_v))
		var tgt: String = String(r["target"])
		var tail: String = ("  " + tgt) if not tgt.is_empty() else ""
		if bool(r["chosen"]):
			lines.append("[color=#86efac]  ▶ %s  %s%s%s[/color]" % [act, val, sig, _esc(tail)])
		else:
			lines.append("[color=#94a3b8]    %s  %s%s%s[/color]" % [act, val, sig, _esc(tail)])
	lines.append("[color=#64748b]%s[/color]" % _esc(method_line(decision)))
	return "\n".join(lines)


## RichTextLabel opens a tag on every `[`; escape it so text (and numbers in
## brackets, if any ever appear) cannot be swallowed as markup.
static func _esc(s: String) -> String:
	return s.replace("[", "[lb]")


static func _target_text(c: Dictionary) -> String:
	var tid: Variant = c.get("target_id", null)
	if tid != null:
		return Loc.t("obs_dec_target_agent", [int(tid)])
	var cell: Variant = c.get("target_cell", null)
	if cell is Array and (cell as Array).size() >= 2:
		var a: Array = cell as Array
		return Loc.t("obs_dec_target_cell", [int(a[0]), int(a[1])])
	var cid: Variant = c.get("cid", null)
	if cid != null:
		return Loc.t("obs_dec_target_cid", [int(cid)])
	return ""
