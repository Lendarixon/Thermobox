shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

varying vec3 v_world_pos;
varying vec3 v_world_norm;
varying vec4 v_chem;

float hash31(vec3 p3) {
	p3 = fract(p3 * 0.1031);
	p3 += dot(p3, p3.zyx + 31.32);
	return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
	p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yxz + 33.33);
	return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3d(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);

	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));

	float nx00 = mix(n000, n100, u.x);
	float nx10 = mix(n010, n110, u.x);
	float nx01 = mix(n001, n101, u.x);
	float nx11 = mix(n011, n111, u.x);

	float nxy0 = mix(nx00, nx10, u.y);
	float nxy1 = mix(nx01, nx11, u.y);

	return mix(nxy0, nxy1, u.z);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float amp = 0.5;
	vec3 q = p;
	for (int i = 0; i < 3; i++) {
		v += amp * noise3d(q);
		q = q * 2.07 + vec3(17.1, 31.7, 11.3);
		amp *= 0.5;
	}
	return v * 1.14285714;
}

vec3 worley3d(vec3 p) {
	vec3 n = floor(p);
	vec3 f = fract(p);
	float d1 = 8.0;
	float d2 = 8.0;
	float cell_id = 0.0;

	for (int z = -1; z <= 1; z++) {
		for (int y = -1; y <= 1; y++) {
			for (int x = -1; x <= 1; x++) {
				vec3 g = vec3(float(x), float(y), float(z));
				vec3 cell = n + g;
				vec3 rnd = hash33(cell);
				vec3 r = g + (0.15 + 0.70 * rnd) - f;
				float d = dot(r, r);
				if (d < d1) {
					d2 = d1;
					d1 = d;
					cell_id = rnd.x;
				} else if (d < d2) {
					d2 = d;
				}
			}
		}
	}

	float f1 = sqrt(d1);
	float f2 = sqrt(d2);
	return vec3(f1, f2 - f1, cell_id);
}

float eval_geo_relief(
	vec3 wp,
	float slope,
	float hardness,
	float crystal_mask,
	float organic_mask,
	out float out_strata,
	out float out_crevice,
	out float out_macro,
	out float out_micro,
	out vec3 out_crystal_w,
	out vec3 out_moss_w
) {
	float macro_n = fbm3(wp * 0.72);
	float mid_n = fbm3(wp * 2.45 + vec3(macro_n * 0.65, -macro_n * 0.42, macro_n * 0.51));
	float micro_n = fbm3(wp * 11.5 + vec3(13.7, -5.2, 8.9));
	float fine_n = noise3d(wp * 26.0 + vec3(-7.3, 4.1, 9.5));
	float ridge_raw = fbm3(wp * 2.15 + vec3(micro_n * 0.32, macro_n * 0.45, -micro_n * 0.24));
	float ridge = 1.0 - abs(ridge_raw * 2.0 - 1.0);
	float crevice = pow(clamp(1.0 - ridge, 0.0, 1.0), mix(2.2, 3.6, hardness));

	// Geological strata bands (gentle on flat tops, crisp sedimentary layers on cliffs)
	float strata_y = wp.y * 3.6 + (macro_n - 0.5) * 2.4 + (mid_n - 0.5) * 0.55;
	float strata_broad = sin(strata_y * 3.14159265) * 0.5 + 0.5;
	float strata_fine = sin(strata_y * 8.4 + macro_n * 1.9) * 0.5 + 0.5;
	float strata_step = mix(strata_broad, smoothstep(0.25, 0.75, strata_broad), hardness * 0.65);
	float strata = mix(strata_step, strata_fine, 0.28);

	float rock_h = mix(0.42 * mid_n + 0.36 * macro_n + 0.22 * micro_n, 0.48 * strata + 0.34 * mid_n + 0.18 * fine_n, slope * 0.80);
	rock_h -= crevice * mix(0.10, 0.22, hardness);

	vec3 cw = vec3(0.5, 0.5, 0.5);
	if (crystal_mask > 0.001) {
		cw = worley3d(wp * 4.6 + vec3(2.1, -3.4, 1.7));
		float facet_bevel = smoothstep(0.0, 0.30, cw.y);
		float crystal_h = mix(0.28, 0.96, facet_bevel) * (1.0 - 0.22 * cw.x);
		rock_h = mix(rock_h, crystal_h, crystal_mask * 0.72);
	}

	// Organic soil & foliage: silky multi-octave turf/leaf variation without Worley bubbles
	vec3 mw = vec3(macro_n, mid_n, fine_n);
	if (organic_mask > 0.001) {
		float turf_wave = 0.54 * macro_n + 0.30 * mid_n + 0.16 * fine_n;
		rock_h = mix(rock_h, turf_wave, organic_mask * 0.78);
	}

	out_strata = strata;
	out_crevice = crevice;
	out_macro = macro_n;
	out_micro = micro_n;
	out_crystal_w = cw;
	out_moss_w = mw;
	return rock_h;
}

float eval_relief_scalar(vec3 wp, float slope, float hardness, float crystal_mask, float organic_mask) {
	float s;
	float c;
	float ma;
	float mi;
	vec3 cw;
	vec3 mw;
	return eval_geo_relief(wp, slope, hardness, crystal_mask, organic_mask, s, c, ma, mi, cw, mw);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_chem = vec4(UV.x, UV.y, UV2.x, UV2.y);
}

void fragment() {
	vec3 wn = normalize(v_world_norm);
	float slope = clamp(1.0 - abs(wn.y), 0.0, 1.0);

	float hardness = clamp(v_chem.x, 0.0, 1.0);
	float luster = clamp(v_chem.y, 0.0, 1.0);
	float temp_k = clamp(v_chem.z * 1000.0 + 200.0, 150.0, 2500.0);
	float organic_flag = clamp(v_chem.w, 0.0, 1.0);

	float crystal_mask = smoothstep(0.60, 0.86, luster);
	float organic_mask = smoothstep(0.45, 0.80, organic_flag);

	float strata = 0.5;
	float crevice = 0.0;
	float macro_n = 0.5;
	float micro_n = 0.5;
	vec3 cw = vec3(0.5);
	vec3 mw = vec3(0.5);

	float h0 = eval_geo_relief(
		v_world_pos, slope, hardness, crystal_mask, organic_mask,
		strata, crevice, macro_n, micro_n, cw, mw
	);

	// 3D finite-difference surface relief gradient -> view-space normal perturbation
	float eps = 0.028;
	float hx = eval_relief_scalar(v_world_pos + vec3(eps, 0.0, 0.0), slope, hardness, crystal_mask, organic_mask);
	float hy = eval_relief_scalar(v_world_pos + vec3(0.0, eps, 0.0), slope, hardness, crystal_mask, organic_mask);
	float hz = eval_relief_scalar(v_world_pos + vec3(0.0, 0.0, eps), slope, hardness, crystal_mask, organic_mask);

	vec3 grad = vec3(hx - h0, hy - h0, hz - h0) / eps;
	vec3 world_bump = grad - wn * dot(grad, wn);
	float b_len = length(world_bump);
	if (b_len > 2.4) {
		world_bump *= 2.4 / b_len;
	}
	vec3 view_bump = (VIEW_MATRIX * vec4(world_bump, 0.0)).xyz;
	float bump_strength = mix(0.09, 0.21, hardness) * (1.0 - organic_mask * 0.45) + 0.16 * crystal_mask + 0.06 * organic_mask;
	NORMAL = normalize(NORMAL - view_bump * bump_strength);

	// Geological base albedo modulation (smooth macro patches, gentle cliff strata, subtle crevices)
	vec3 albedo_col = COLOR.rgb;
	float strata_mod = mix(0.90, 1.09, strata);
	float grain_mod = mix(0.94, 1.06, micro_n);
	float strata_blend = mix(1.0, strata_mod, 0.14 + 0.58 * slope);
	float crevice_ao = 1.0 - crevice * mix(0.14, 0.26, hardness);

	albedo_col *= strata_blend * grain_mod * crevice_ao;
	// Subtle geological warmth/coolness variation across rock macro-patches
	vec3 mineral_shift = mix(vec3(0.95, 0.96, 1.03), vec3(1.05, 0.99, 0.93), macro_n);
	albedo_col *= mix(vec3(1.0), mineral_shift, 0.65 * (1.0 - organic_mask));

	// Organic bio-humus / velvety vegetation variation
	if (organic_mask > 0.001) {
		float patch_shade = mix(0.91, 1.09, mw.x) * mix(0.95, 1.05, mw.z);
		vec3 bio_warm = albedo_col * patch_shade * mix(vec3(0.97, 0.98, 0.95), vec3(1.02, 1.06, 0.93), mw.y);
		albedo_col = mix(albedo_col, bio_warm, organic_mask);
	}

	// Mineral / crystalline facet highlights & metallic sparkle
	float view_fres = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.5);
	if (crystal_mask > 0.001) {
		float edge_rim = 1.0 - smoothstep(0.0, 0.16, cw.y);
		float facet_tone = mix(0.82, 1.24, cw.z);
		float sparkle = pow(clamp(dot(NORMAL, VIEW), 0.0, 1.0), 6.0) * (0.4 + 0.6 * cw.z);
		vec3 crystal_col = albedo_col * facet_tone + vec3(0.22, 0.25, 0.30) * (edge_rim * 0.55 + sparkle * 0.35 + view_fres * 0.25);
		albedo_col = mix(albedo_col, crystal_col, crystal_mask);
	}

	// Base PBR surface roughness & metallicity
	float base_rough = mix(0.89, 0.80, hardness) + crevice * 0.06;
	base_rough = mix(base_rough, 0.74, organic_mask);
	base_rough = mix(base_rough, 0.25, crystal_mask);
	float metallic_val = clamp(crystal_mask * 0.42 * (1.0 - organic_mask * 0.8), 0.0, 0.42);
	float spec_val = 0.55;

	// Thermodynamic physics: Frost (< 273.15 K)
	if (temp_k < 273.15) {
		float cold_depth = clamp((273.15 - temp_k) / 48.0, 0.0, 1.0);
		float cold_onset = mix(0.30, 1.0, cold_depth);
		float up_mask = clamp(wn.y * 0.75 + 0.25, 0.15, 1.0);
		float frost_pattern = smoothstep(0.24, 0.76, micro_n * 0.62 + macro_n * 0.38 + up_mask * 0.34);
		float frost = clamp(cold_onset * (up_mask * 0.55 + frost_pattern * 0.55), 0.0, 1.0);

		vec3 frost_col = vec3(0.82, 0.92, 0.99);
		albedo_col = mix(albedo_col, frost_col, frost * 0.62);
		base_rough = mix(base_rough, 0.24, frost * 0.88);
		metallic_val = mix(metallic_val, 0.08, frost);
		spec_val = mix(spec_val, 0.78, frost);
	}

	// Thermodynamic physics: Creeping crevice incandescence (> 390.0 K)
	vec3 emission_col = vec3(0.0);
	if (temp_k > 390.0) {
		float heat_norm = clamp((temp_k - 390.0) / 1100.0, 0.0, 1.0);
		float fissure_mask = smoothstep(0.14, 0.82, crevice + 0.32 * (1.0 - micro_n));
		float glow_mask = clamp(heat_norm * (0.35 + 1.45 * fissure_mask), 0.0, 1.0);

		vec3 cherry = vec3(0.68, 0.04, 0.01);
		vec3 molten = vec3(1.00, 0.36, 0.04);
		vec3 amber_white = vec3(1.00, 0.88, 0.56);
		float ramp_t = clamp(heat_norm * 0.75 + fissure_mask * 0.35, 0.0, 1.0);
		vec3 blackbody = ramp_t < 0.5
			? mix(cherry, molten, ramp_t * 2.0)
			: mix(molten, amber_white, (ramp_t - 0.5) * 2.0);

		albedo_col = mix(albedo_col, albedo_col * 0.55, heat_norm * 0.45);
		emission_col = blackbody * glow_mask * mix(0.85, 3.80, heat_norm);
	}

	ALBEDO = clamp(albedo_col, vec3(0.0), vec3(1.0));
	ROUGHNESS = clamp(base_rough, 0.08, 1.0);
	METALLIC = clamp(metallic_val, 0.0, 1.0);
	SPECULAR = spec_val;
	EMISSION = emission_col;
}
