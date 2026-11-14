class_name VoxelCatalog
extends RefCounted

const AIR_CID: int = -1

const PROP_KEYS: Array[String] = [
	"energy_yield",
	"toxicity",
	"nutrition",
	"density",
	"hardness",
	"stability",
	"threshold",
	"retention",
	"power",
	"defense",
]

const ROLE_NAMES: Array[String] = [
	"store",
	"defend",
	"move",
	"react",
	"harvest",
]

const SOLVENT_FORMULAS: Array[String] = ["H2O", "NH3", "HF", "CH4", "H2S"]

const DEFAULT_ELEMENTS: Array[String] = ["H", "C", "N", "O", "F", "Si", "P", "S", "Cl"]

static var _compounds: Dictionary = {} # int (cid) -> Dictionary
static var _reactions: Array[Dictionary] = []
static var _element_symbols: Array[String] = []
static var _formula_to_cid: Dictionary = {} # String -> int
static var _loaded_from_bridge: bool = false
static var _chem_hash: String = ""
static var _preferred_food_cid: int = -1


static func reset() -> void:
	_compounds.clear()
	_reactions.clear()
	_element_symbols.clear()
	_formula_to_cid.clear()
	_loaded_from_bridge = false
	_chem_hash = ""
	_preferred_food_cid = -1


static func is_loaded_from_bridge() -> bool:
	return _loaded_from_bridge


static func chem_hash() -> String:
	return _chem_hash


static func element_symbols() -> Array[String]:
	return _element_symbols.duplicate()


static func load_from_bridge(data: Dictionary) -> void:
	if data.is_empty():
		return
	var src: Dictionary = data
	if not src.has("compounds") and src.has("data"):
		var inner: Variant = src.get("data", null)
		if inner is Dictionary:
			src = inner as Dictionary

	var incoming_hash: String = String(src.get("chem_hash", ""))
	if not incoming_hash.is_empty() and not _chem_hash.is_empty() and incoming_hash != _chem_hash:
		reset()
	if not incoming_hash.is_empty():
		_chem_hash = incoming_hash

	if src.has("food_cid"):
		_preferred_food_cid = int(src.get("food_cid", -1))

	var syms_raw: Variant = src.get("element_symbols", null)
	if syms_raw is Array:
		var syms_arr: Array = syms_raw as Array
		if not syms_arr.is_empty():
			_element_symbols.clear()
			for sym_v: Variant in syms_arr:
				_element_symbols.append(String(sym_v))

	var raw_compounds: Variant = src.get("compounds", null)
	var is_full_catalog: bool = src.has("reactions") or src.has("element_symbols")
	var got_compounds: bool = false
	if raw_compounds is Array:
		var carr: Array = raw_compounds as Array
		if not carr.is_empty():
			if not _loaded_from_bridge or is_full_catalog:
				_compounds.clear()
				_formula_to_cid.clear()
			for idx: int in range(carr.size()):
				var entry_v: Variant = carr[idx]
				if entry_v is Dictionary:
					var entry: Dictionary = entry_v as Dictionary
					var cid_val: int = int(entry.get("cid", idx))
					_register_compound(cid_val, entry)
					got_compounds = true
	elif raw_compounds is Dictionary:
		var cdict: Dictionary = raw_compounds as Dictionary
		if not cdict.is_empty():
			if not _loaded_from_bridge or is_full_catalog:
				_compounds.clear()
				_formula_to_cid.clear()
			for key_v: Variant in cdict.keys():
				var entry_v: Variant = cdict[key_v]
				if entry_v is Dictionary:
					var entry: Dictionary = entry_v as Dictionary
					var cid_val: int = int(entry.get("cid", int(String(key_v))))
					_register_compound(cid_val, entry)
					got_compounds = true

	if got_compounds:
		_loaded_from_bridge = true

	var raw_rxns: Variant = src.get("reactions", null)
	if raw_rxns is Array:
		var rarr: Array = raw_rxns as Array
		_reactions.clear()
		for r_v: Variant in rarr:
			if r_v is Dictionary:
				_reactions.append((r_v as Dictionary).duplicate(true))


static func ensure_defaults(syms: Array) -> void:
	if _loaded_from_bridge and not _compounds.is_empty():
		return

	var target_syms: Array[String] = []
	if syms.is_empty():
		for s: String in DEFAULT_ELEMENTS:
			target_syms.append(s)
	else:
		for sv: Variant in syms:
			var s_str: String = String(sv).strip_edges()
			if not s_str.is_empty():
				target_syms.append(s_str)
	if target_syms.is_empty():
		for s: String in DEFAULT_ELEMENTS:
			target_syms.append(s)

	if not _compounds.is_empty() and target_syms == _element_symbols:
		return

	_compounds.clear()
	_formula_to_cid.clear()
	_element_symbols = target_syms.duplicate()

	for i: int in range(target_syms.size()):
		var sym: String = target_syms[i]
		var spec: Dictionary = _default_element_spec(i, sym)
		_register_compound(i, spec)


static func has_cid(cid: int) -> bool:
	return cid >= 0 and _compounds.has(cid)


static func all_cids() -> Array[int]:
	var keys_raw: Array = _compounds.keys()
	var out: Array[int] = []
	for kv: Variant in keys_raw:
		out.append(int(kv))
	out.sort()
	return out


static func all_reactions() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for rxn: Dictionary in _reactions:
		out.append(rxn.duplicate(true))
	return out


static func compound_info(cid: int) -> Dictionary:
	if not _compounds.has(cid):
		return {}
	return (_compounds[cid] as Dictionary).duplicate(true)


static func formula(cid: int) -> String:
	if cid == AIR_CID:
		return "Air"
	if _compounds.has(cid):
		var d: Dictionary = _compounds[cid] as Dictionary
		return String(d.get("formula", "cid:%d" % cid))
	return "cid:%d" % cid


static func short_name(cid: int) -> String:
	if cid == AIR_CID:
		return "Air"
	if _compounds.has(cid):
		var d: Dictionary = _compounds[cid] as Dictionary
		var sname: String = String(d.get("short_name", ""))
		if not sname.is_empty():
			return sname
		return String(d.get("formula", "cid:%d" % cid))
	return "cid:%d" % cid


static func prop(cid: int, key: String, fallback: float = 0.0) -> float:
	if not _compounds.has(cid):
		return fallback
	var d: Dictionary = _compounds[cid] as Dictionary
	var pdict: Dictionary = d.get("props", {})
	if pdict.has(key):
		return float(pdict[key])
	if d.has(key):
		var v: Variant = d[key]
		if v is float or v is int:
			return float(v)
	return fallback


static func melt_point_K(cid: int) -> float:
	if not _compounds.has(cid):
		return 350.0
	var d: Dictionary = _compounds[cid] as Dictionary
	return float(d.get("melt_K", 350.0))


static func boil_point_K(cid: int) -> float:
	if not _compounds.has(cid):
		return 800.0
	var d: Dictionary = _compounds[cid] as Dictionary
	return float(d.get("boil_K", melt_point_K(cid) + 250.0))


static func base_color(cid: int) -> Color:
	if cid == AIR_CID:
		return Color(0.0, 0.0, 0.0, 0.0)
	if _compounds.has(cid):
		var d: Dictionary = _compounds[cid] as Dictionary
		var c: Variant = d.get("color", null)
		if c is Color:
			return c as Color
	return _derive_compound_color(formula(cid), {}, cid)


static func thermal_color(base: Color, temp_k: float) -> Color:
	var out: Color = base
	if temp_k < 273.15:
		var cold_t: float = clampf((273.15 - temp_k) / 80.0, 0.0, 1.0)
		var frost: Color = Color("#cbe8ff")
		frost.a = base.a
		out = base.lerp(frost, cold_t * 0.62)
	elif temp_k > 400.0:
		var hot_t: float = clampf((temp_k - 400.0) / 700.0, 0.0, 1.0)
		var ember: Color = Color("#ff6217")
		var amber: Color = Color("#ffd166")
		var glow: Color = ember.lerp(amber, clampf((hot_t - 0.30) / 0.70, 0.0, 1.0))
		glow.a = base.a
		out = base.lerp(glow, clampf(0.24 + hot_t * 0.72, 0.0, 0.92))
	elif temp_k > 330.0:
		var warm_t: float = clampf((temp_k - 330.0) / 70.0, 0.0, 1.0)
		var warm: Color = Color("#e89a56")
		warm.a = base.a
		out = base.lerp(warm, warm_t * 0.14)
	out.a = base.a
	return out


static func is_liquid_at(cid: int, temp_k: float) -> bool:
	if cid == AIR_CID or not _compounds.has(cid):
		return false
	var d: Dictionary = _compounds[cid] as Dictionary
	var form: String = String(d.get("formula", ""))
	var mp: float = float(d.get("melt_K", 350.0))
	if temp_k < mp:
		return false
	if SOLVENT_FORMULAS.has(form):
		return true
	if bool(d.get("is_liquid", false)):
		return true
	var hardness: float = prop(cid, "hardness", 0.4)
	var stability: float = prop(cid, "stability", 0.5)
	var fluidity: float = 1.0 - stability
	if hardness < 0.25 and fluidity > 0.45 and temp_k >= mp:
		return true
	return false


static func is_translucent(cid: int, temp_k: float) -> bool:
	if cid == AIR_CID or not _compounds.has(cid):
		return false
	if is_liquid_at(cid, temp_k):
		return true
	var d: Dictionary = _compounds[cid] as Dictionary
	var form: String = String(d.get("formula", ""))
	if SOLVENT_FORMULAS.has(form):
		return true
	if bool(d.get("translucent", false)):
		return true
	return false


static func role_mult(cid: int, role: String) -> float:
	if not _compounds.has(cid):
		return 1.0
	var d: Dictionary = _compounds[cid] as Dictionary
	var effects: Dictionary = d.get("matter_effects", {})
	if effects.has(role):
		return float(effects[role])
	return _compute_matter_effect_mult(d.get("props", {}), role)


static func emergent_role_label(cid: int) -> String:
	if not _compounds.has(cid):
		return "store"
	var d: Dictionary = _compounds[cid] as Dictionary
	var explicit_role: String = String(d.get("dominant_role", ""))
	if ROLE_NAMES.has(explicit_role):
		return explicit_role

	var best_role: String = "store"
	var best_score: float = -1.0
	for r: String in ROLE_NAMES:
		var m: float = role_mult(cid, r)
		var score: float = 0.0
		if r == "move" or r == "store":
			score = maxf(0.0, 1.0 - m)
		else:
			score = maxf(0.0, m - 1.0)
		if score > best_score:
			best_score = score
			best_role = r
	return best_role


static func find_cid_by_formula(f: String, fallback: int = 0) -> int:
	if f.is_empty():
		return fallback
	if _formula_to_cid.has(f):
		return int(_formula_to_cid[f])
	var low: String = f.to_lower()
	for k: Variant in _formula_to_cid.keys():
		if String(k).to_lower() == low:
			return int(_formula_to_cid[k])
	return fallback


static func primary_solid_cid() -> int:
	var cids: Array[int] = all_cids()
	if cids.is_empty():
		return 0
	var best_cid: int = cids[0]
	var best_score: float = -9999.0
	for cid: int in cids:
		var form: String = formula(cid)
		if SOLVENT_FORMULAS.has(form) or is_liquid_at(cid, 290.0):
			continue
		var hard: float = prop(cid, "hardness", 0.3)
		var stab: float = prop(cid, "stability", 0.5)
		var dens: float = prop(cid, "density", 0.4)
		var ey: float = prop(cid, "energy_yield", 0.0)
		var tox: float = prop(cid, "toxicity", 0.0)
		var score: float = hard * 2.2 + stab * 1.4 + dens * 1.1 - tox * 0.25
		if form.contains("Si"):
			score += 0.65
		elif form.contains("C"):
			score += 0.35
		if ey > 40.0:
			score -= 0.35
		if melt_point_K(cid) < 350.0:
			score -= 0.8
		if score > best_score:
			best_score = score
			best_cid = cid
	return best_cid


static func water_cid() -> int:
	if _compounds.is_empty():
		return AIR_CID
	for solv: String in SOLVENT_FORMULAS:
		var found: int = find_cid_by_formula(solv, -1)
		if found >= 0:
			return found
	var cids: Array[int] = all_cids()
	for cid: int in cids:
		if is_liquid_at(cid, 290.0):
			return cid
	for elem_f: String in ["O", "H"]:
		var ef: int = find_cid_by_formula(elem_f, -1)
		if ef >= 0:
			return ef
	return cids[0]


static func food_or_bio_cid() -> int:
	if _preferred_food_cid >= 0 and has_cid(_preferred_food_cid):
		return _preferred_food_cid
	for bio_f: String in ["C2H6O", "C2H4O", "CH2O", "C3H6O3", "CH4O"]:
		var found: int = find_cid_by_formula(bio_f, -1)
		if found >= 0:
			return found
	var cids: Array[int] = all_cids()
	if cids.is_empty():
		return 0
	var best_cid: int = cids[0]
	var best_score: float = -9999.0
	for cid: int in cids:
		var form: String = formula(cid)
		if SOLVENT_FORMULAS.has(form):
			continue
		var nutr: float = prop(cid, "nutrition", 0.0)
		var ey: float = prop(cid, "energy_yield", 0.0)
		var tox: float = prop(cid, "toxicity", 0.0)
		var score: float = nutr * (1.0 - tox * 0.5) + minf(ey, 600.0) * 0.008
		if form.contains("C") and form.contains("H"):
			score += 1.2
		elif form.contains("C"):
			score += 0.6
		if score > best_score:
			best_score = score
			best_cid = cid
	return best_cid


static func fuel_or_react_cid() -> int:
	var cids: Array[int] = all_cids()
	if cids.is_empty():
		return 0
	var best_cid: int = cids[0]
	var best_score: float = -9999.0
	for cid: int in cids:
		var form: String = formula(cid)
		if SOLVENT_FORMULAS.has(form):
			continue
		var ey: float = prop(cid, "energy_yield", 0.0)
		var pwr: float = prop(cid, "power", 0.0)
		var nutr: float = prop(cid, "nutrition", 0.0)
		var rmult: float = role_mult(cid, "react")
		var score: float = minf(ey, 700.0) * 0.004 + pwr * 2.2 + (rmult - 1.0) * 2.5 - nutr * 1.2
		if form == "S" or form == "S2" or form == "P" or form == "P2":
			score += 0.8
		if score > best_score:
			best_score = score
			best_cid = cid
	return best_cid


static func _register_compound(cid: int, raw: Dictionary) -> void:
	if cid < 0:
		return
	var form: String = String(raw.get("formula", raw.get("symbol", "cid:%d" % cid))).strip_edges()
	if form.is_empty():
		form = "cid:%d" % cid

	var sname: String = String(raw.get("short_name", raw.get("name", raw.get("label", form)))).strip_edges()
	if sname.is_empty():
		sname = form

	var props_dict: Dictionary = _parse_props_dict(raw)
	var n_atoms: int = int(raw.get("n_atoms", 1))
	var atoms_v: Variant = raw.get("atoms", null)
	if atoms_v is Array:
		n_atoms = maxi(1, (atoms_v as Array).size())
	else:
		n_atoms = maxi(1, _count_formula_atoms(form))

	var mass_val: float = float(raw.get("mass", float(n_atoms) * 12.0))
	var form_e: float = float(raw.get("formation_energy", raw.get("energy", 0.0)))

	var melt_k: float = float(raw.get("melt_point_K", raw.get("melt_K", raw.get("mp_K", -1.0))))
	if melt_k <= 0.0:
		melt_k = _derive_melt_point_K(form, props_dict, n_atoms)

	var boil_k: float = float(raw.get("boil_point_K", raw.get("boil_K", raw.get("bp_K", -1.0))))
	if boil_k <= 0.0:
		boil_k = _derive_boil_point_K(form, melt_k, props_dict)

	var effects_dict: Dictionary = {}
	var raw_eff: Variant = raw.get("matter_effects", raw.get("role_mults", raw.get("effects", null)))
	if raw_eff is Dictionary:
		var ed: Dictionary = raw_eff as Dictionary
		for rk: Variant in ed.keys():
			effects_dict[String(rk)] = float(ed[rk])
	for role: String in ["move", "carry", "harvest", "store", "react", "defend"]:
		if not effects_dict.has(role):
			effects_dict[role] = _compute_matter_effect_mult(props_dict, role)

	var col: Color
	var raw_col: Variant = raw.get("color", raw.get("hex_color", null))
	if raw_col is Color:
		col = raw_col as Color
	elif raw_col is String and not String(raw_col).is_empty():
		col = Color(String(raw_col))
	elif raw_col is Array and (raw_col as Array).size() >= 3:
		var ca: Array = raw_col as Array
		var alpha: float = float(ca[3]) if ca.size() >= 4 else 1.0
		col = Color(float(ca[0]), float(ca[1]), float(ca[2]), alpha)
	else:
		col = _derive_compound_color(form, props_dict, cid)

	if form == "H2O":
		col.a = minf(col.a, 0.74)
	elif SOLVENT_FORMULAS.has(form) or form == "CO2":
		col.a = minf(col.a, 0.78)

	var entry: Dictionary = {
		"cid": cid,
		"formula": form,
		"short_name": sname,
		"n_atoms": n_atoms,
		"mass": mass_val,
		"formation_energy": form_e,
		"props": props_dict,
		"melt_K": melt_k,
		"boil_K": boil_k,
		"matter_effects": effects_dict,
		"dominant_role": String(raw.get("dominant_role", "")),
		"is_liquid": bool(raw.get("is_liquid", false)),
		"translucent": bool(raw.get("translucent", false)),
		"color": col,
	}
	_compounds[cid] = entry
	if not _formula_to_cid.has(form):
		_formula_to_cid[form] = cid


static func _parse_props_dict(raw: Dictionary) -> Dictionary:
	var out: Dictionary = {}
	var raw_p: Variant = raw.get("props", raw.get("properties", null))
	if raw_p is Array:
		var parr: Array = raw_p as Array
		for i: int in range(mini(parr.size(), PROP_KEYS.size())):
			out[PROP_KEYS[i]] = float(parr[i])
	elif raw_p is Dictionary:
		var pd: Dictionary = raw_p as Dictionary
		for k: Variant in pd.keys():
			out[String(k)] = float(pd[k])

	for pk: String in PROP_KEYS:
		if not out.has(pk):
			if raw.has(pk):
				out[pk] = float(raw[pk])
			else:
				out[pk] = _fallback_prop_default(pk)
	return out


static func _fallback_prop_default(key: String) -> float:
	match key:
		"density":
			return 0.45
		"hardness":
			return 0.40
		"stability":
			return 0.60
		"threshold":
			return 0.50
		"retention":
			return 0.35
		"power":
			return 0.25
		"defense":
			return 0.30
		_:
			return 0.0


static func _compute_matter_effect_mult(props: Dictionary, role: String) -> float:
	var ey: float = float(props.get("energy_yield", 0.0))
	var tox: float = float(props.get("toxicity", 0.0))
	var dens: float = float(props.get("density", 0.45))
	var hard: float = float(props.get("hardness", 0.40))
	var stab: float = float(props.get("stability", 0.60))
	var thresh: float = float(props.get("threshold", 0.50))
	var ret: float = float(props.get("retention", 0.35))
	var pwr: float = float(props.get("power", 0.25))
	var defn: float = float(props.get("defense", 0.30))

	var raw_score: float = 0.0
	match role:
		"move":
			raw_score = -0.5 * hard - 0.5 * dens + 0.5 * tox - 1.0 * hard * dens
		"carry":
			raw_score = -0.3 * pwr - 0.3 * ey - 1.4 * pwr * ey
		"store":
			raw_score = -1.0 * stab - 0.4 * ret + 1.2 * tox
		"harvest":
			raw_score = 0.3 * hard + 0.3 * pwr + 1.4 * hard * pwr
		"defend":
			raw_score = 1.4 * defn + 0.3 * hard + 0.3 * stab
		"react":
			raw_score = 0.7 * pwr + 0.5 * thresh + 0.4 * ret + 0.2 * stab + 0.6 * pwr * thresh

	var score: float = raw_score * log(2.0) # log1p(1.0)
	var log_scale: float = log(5.0)
	return exp(log_scale * tanh(score))


static func _derive_melt_point_K(form: String, props: Dictionary, n_atoms: int) -> float:
	match form:
		"H2O":
			return 273.15
		"NH3":
			return 195.42
		"HF":
			return 189.55
		"CH4":
			return 90.69
		"H2S":
			return 187.70
		"CO2":
			return 216.58
		"S", "S2":
			return 388.36
		"P", "P2":
			return 317.30
		"C", "C2":
			return 3823.0
		"Si", "Si2":
			return 1687.0
		"SiO2":
			return 1986.0
		"C2H6O":
			return 351.0
	if form.contains("Si") and n_atoms >= 2:
		return 1450.0
	var hard: float = float(props.get("hardness", 0.40))
	var dens: float = float(props.get("density", 0.45))
	var stab: float = float(props.get("stability", 0.60))
	return 165.0 + 460.0 * hard + 250.0 * stab + 180.0 * dens + 14.0 * minf(float(n_atoms), 12.0)


static func _derive_boil_point_K(form: String, melt_k: float, props: Dictionary) -> float:
	match form:
		"H2O":
			return 373.15
		"NH3":
			return 239.81
		"HF":
			return 292.65
		"CH4":
			return 111.66
		"H2S":
			return 212.90
		"C2H6O":
			return 510.0
	var stab: float = float(props.get("stability", 0.60))
	return melt_k + 110.0 + 260.0 * stab


static func _default_element_spec(cid: int, sym: String) -> Dictionary:
	var hard: float = 0.42
	var dens: float = 0.46
	var stab: float = 0.62
	var ey: float = 0.0
	var nutr: float = 0.40
	var tox: float = 0.35
	var pwr: float = 0.25
	var defn: float = 0.32
	var melt_k: float = 650.0
	var col: Color = _element_palette_color(sym)

	match sym:
		"Si":
			hard = 0.64
			dens = 0.58
			stab = 0.78
			melt_k = 1687.0
			defn = 0.52
		"C":
			hard = 0.56
			dens = 0.52
			stab = 0.74
			nutr = 0.65
			ey = 120.0
			melt_k = 3823.0
			defn = 0.48
		"S":
			hard = 0.28
			dens = 0.44
			stab = 0.54
			ey = 180.0
			pwr = 0.45
			tox = 0.55
			melt_k = 388.36
		"P":
			hard = 0.27
			dens = 0.42
			stab = 0.50
			ey = 210.0
			pwr = 0.48
			nutr = 0.55
			melt_k = 317.30
		"N":
			hard = 0.36
			dens = 0.45
			stab = 0.65
			nutr = 0.52
			melt_k = 420.0
		"O":
			hard = 0.38
			dens = 0.46
			stab = 0.68
			nutr = 0.55
			melt_k = 460.0
		"H":
			hard = 0.30
			dens = 0.32
			stab = 0.58
			ey = 90.0
			nutr = 0.60
			melt_k = 340.0
		"F":
			hard = 0.34
			dens = 0.46
			stab = 0.58
			tox = 0.62
			pwr = 0.40
			melt_k = 410.0
		"Cl":
			hard = 0.35
			dens = 0.48
			stab = 0.56
			tox = 0.64
			pwr = 0.38
			melt_k = 430.0

	return {
		"cid": cid,
		"formula": sym,
		"short_name": sym,
		"n_atoms": 1,
		"mass": 12.0,
		"melt_K": melt_k,
		"color": col,
		"props": {
			"energy_yield": ey,
			"toxicity": tox,
			"nutrition": nutr,
			"density": dens,
			"hardness": hard,
			"stability": stab,
			"threshold": 0.50,
			"retention": hard * stab,
			"power": pwr,
			"defense": defn,
		},
	}


static func _element_palette_color(sym: String) -> Color:
	match sym:
		"C":
			return Color("#363d49")
		"H":
			return Color("#b8d4ea")
		"N":
			return Color("#5c78ad")
		"O":
			return Color("#8bb9df")
		"F":
			return Color("#52cf9f")
		"Si":
			return Color("#788698")
		"P":
			return Color("#d96b43")
		"S":
			return Color("#dfba2c")
		"Cl":
			return Color("#7db548")
		_:
			return Color("#8e99a8")


static func _parse_formula_counts(form: String) -> Dictionary:
	var counts: Dictionary = {}
	var n: int = form.length()
	var i: int = 0
	while i < n:
		var ch: String = form.substr(i, 1)
		if ch >= "A" and ch <= "Z":
			var sym: String = ch
			i += 1
			if i < n:
				var ch2: String = form.substr(i, 1)
				if ch2 >= "a" and ch2 <= "z":
					sym += ch2
					i += 1
			var num_str: String = ""
			while i < n:
				var cd: String = form.substr(i, 1)
				if cd >= "0" and cd <= "9":
					num_str += cd
					i += 1
				else:
					break
			var cnt: int = int(num_str) if not num_str.is_empty() else 1
			counts[sym] = int(counts.get(sym, 0)) + cnt
		else:
			i += 1
	return counts


static func _count_formula_atoms(form: String) -> int:
	var counts: Dictionary = _parse_formula_counts(form)
	var total: int = 0
	for k: Variant in counts.keys():
		total += int(counts[k])
	return maxi(1, total)


static func _derive_compound_color(form: String, props: Dictionary, cid: int) -> Color:
	match form:
		"H2O":
			return Color(0.16, 0.56, 0.84, 0.72)
		"NH3":
			return Color(0.49, 0.55, 0.96, 0.76)
		"HF":
			return Color(0.36, 0.86, 0.72, 0.76)
		"CH4":
			return Color(0.30, 0.82, 0.76, 0.76)
		"H2S":
			return Color(0.78, 0.84, 0.30, 0.76)
		"CO2":
			return Color(0.78, 0.84, 0.90, 0.78)
		"C2H6O":
			return Color("#25b889")
		"C2H4O", "CH2O":
			return Color("#499848")
		"C2H4O2", "C3H6O3":
			return Color("#5c8f43")
		"CH4O":
			return Color("#7b5c3d")
		"C2H5NO2", "CH4N2O", "CH3NO":
			return Color("#53847a")
		"C", "C2":
			return Color("#2e3440")
		"Si", "Si2":
			return Color("#778596")
		"S", "S2":
			return Color("#e2bd2b")
		"P", "P2":
			return Color("#dc6a41")
		"N", "N2":
			return Color("#5a74ab")

	var counts: Dictionary = _parse_formula_counts(form)
	if not counts.is_empty():
		var r_acc: float = 0.0
		var g_acc: float = 0.0
		var b_acc: float = 0.0
		var w_acc: float = 0.0
		for k: Variant in counts.keys():
			var sym: String = String(k)
			var cnt: float = float(counts[k])
			var ec: Color = _element_palette_color(sym)
			r_acc += ec.r * cnt
			g_acc += ec.g * cnt
			b_acc += ec.b * cnt
			w_acc += cnt
		if w_acc > 0.0:
			var mixed: Color = Color(r_acc / w_acc, g_acc / w_acc, b_acc / w_acc, 1.0)
			var ey: float = float(props.get("energy_yield", 0.0))
			var hard: float = float(props.get("hardness", 0.4))
			if ey > 100.0 and counts.has("C") and counts.has("H"):
				mixed = mixed.lerp(Color("#3b9655"), 0.42)
			elif hard > 0.55:
				mixed = mixed.lerp(Color("#8c9bb0"), 0.25)
			var jitter: float = float((absi(hash(form)) % 13) - 6) * 0.012
			mixed.r = clampf(mixed.r + jitter, 0.05, 0.98)
			mixed.g = clampf(mixed.g + jitter * 0.7, 0.05, 0.98)
			mixed.b = clampf(mixed.b - jitter * 0.5, 0.05, 0.98)
			return mixed

	var h: int = absi(hash(cid * 2654435761)) % 360
	return Color.from_hsv(float(h) / 360.0, 0.45, 0.72, 1.0)
