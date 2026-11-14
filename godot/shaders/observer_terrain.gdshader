shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

uniform vec3 u_cam_pos = vec3(0.0, 100.0, 0.0);
uniform float u_morph_start = 200.0;
uniform float u_morph_end = 400.0;
uniform vec2 u_planet_size = vec2(32000.0, 32000.0);
uniform float u_water_y = 7.425;
uniform sampler2D u_mineral_tex : source_color, filter_linear, repeat_disable;
uniform sampler2D u_soil_tex : filter_linear, repeat_disable;
uniform bool u_has_moisture_tex = false;

varying vec3 v_world_pos;
varying vec3 v_world_norm;
varying float v_cam_dist;
varying vec2 v_uv;

float hash21(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// # observer: sub-cell micro-relief heightfield for starlight surface texture
float micro_height(vec2 xz) {
	float h1 = value_noise(xz * 0.18);
	float h2 = value_noise(xz * 0.62);
	float h3 = value_noise(xz * 2.10);
	return h1 * 0.55 + h2 * 0.30 + h3 * 0.15;
}

void vertex() {
	vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float d = distance(u_cam_pos, world_pos);
	float morph_k = clamp((d - u_morph_start) / max(u_morph_end - u_morph_start, 1.0), 0.0, 1.0);
	VERTEX.y += UV2.x * morph_k;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_cam_dist = d;
	v_uv = UV;
}

void fragment() {
	// Vertex colors (ObserverRelief.surface_color, sRGB) arrive already linearised by
	// the engine: measured with scripts/observer/ColorProbe.gd — an extra pow(2.2)
	// turned the world's sand albedo (0.95,0.75,0.42) into orange (0.78,0.47,0.13).
	vec3 col = max(COLOR.rgb, vec3(0.0));
	vec2 clamped_uv = clamp(v_uv, vec2(0.0), vec2(1.0));
	vec4 min_tint = texture(u_mineral_tex, clamped_uv);
	vec2 soil = texture(u_soil_tex, clamped_uv).rg;
	float soil_moist = clamp(soil.r, 0.0, 1.0);
	float soil_rough = clamp(soil.g, 0.0, 1.0);
	float slope = clamp(1.0 - v_world_norm.y, 0.0, 1.0);
	float rel_y = v_world_pos.y - u_water_y;

	// Wet-soil darkening from terrain.moisture when available as texture:
	// Lobell & Asner 2002 (Soil Sci. Soc. Am. J. 66:722) — reflectance decays exponentially with moisture.
	if (u_has_moisture_tex) {
		col *= exp(-0.55 * soil_moist);
	}

	if (min_tint.a > 0.502) {
		float f_cover = clamp((min_tint.a - 0.5) * 2.0, 0.0, 0.92);
		float land_mask = smoothstep(-2.0, 4.0, rel_y);
		float cliff_mask = 1.0 - smoothstep(0.22, 0.48, slope);
		// Beer-Lambert canopy self-shading (neutral across channels)
		float canopy_shade = exp(-0.35 * clamp((f_cover - 0.35) / 0.57, 0.0, 1.0));
		vec3 canopy_col = min_tint.rgb * canopy_shade;
		col = mix(col, canopy_col, f_cover * land_mask * cliff_mask);
	} else if (min_tint.a > 0.01) {
		float min_str = clamp(min_tint.a * 2.0, 0.0, 1.0);
		vec3 min_lin = max(min_tint.rgb, vec3(0.0)); // source_color sampler is already linear
		col = mix(col, min_lin, min_str * 0.25);
	}

	// # observer: smooth non-periodic macro & mid-scale geological variation
	float macro_n = value_noise(v_world_pos.xz * 0.0018);
	float mid_n = value_noise(v_world_pos.xz * 0.011);
	float mid_fade = 1.0 - smoothstep(1500.0, 7500.0, v_cam_dist);
	// Exposed rock patches on slopes: same mineral color, darkened neutrally by roughness
	// (microfacet cavity self-shadowing, Hapke / Oren-Nayar).
	float rock_patch = smoothstep(0.18, 0.45, slope) * smoothstep(0.35, 0.72, mid_n) * mid_fade;
	col *= (1.0 - 0.35 * soil_rough * rock_patch);
	col *= mix(0.93, 1.07, macro_n);

	// # observer: close-up tactile micro-grain & micro-normal relief (fades out before orbit to avoid moire)
	float close_fade = 1.0 - smoothstep(140.0, 1100.0, v_cam_dist);
	if (close_fade > 0.01) {
		float g1 = value_noise(v_world_pos.xz * 0.35);
		float g2 = value_noise(v_world_pos.xz * 1.65);
		float g3 = value_noise(v_world_pos.xz * 6.50);
		float grain = ((g1 * 0.50 + g2 * 0.32 + g3 * 0.18) - 0.5) * 0.12 * close_fade;
		col *= clamp(1.0 + grain, 0.85, 1.15);

		float eps = 0.25;
		float dhdx = (micro_height(v_world_pos.xz + vec2(eps, 0.0)) - micro_height(v_world_pos.xz - vec2(eps, 0.0))) / (2.0 * eps);
		float dhdz = (micro_height(v_world_pos.xz + vec2(0.0, eps)) - micro_height(v_world_pos.xz - vec2(0.0, eps))) / (2.0 * eps);
		float micro_amp = 0.08 * mix(0.65, 1.35, soil_rough) * close_fade;
		vec3 grad = vec3(dhdx, 0.0, dhdz) * micro_amp;
		vec3 n_world = normalize(v_world_norm - (grad - v_world_norm * dot(v_world_norm, grad)));
		NORMAL = normalize((VIEW_MATRIX * vec4(n_world, 0.0)).xyz);
	}

	// Per-pixel shoreline saturation smoothing (neutral Lobell & Asner 2002 exponential darkening)
	float wet_band = 1.0 - smoothstep(-2.0, 5.5, rel_y);
	col *= exp(-0.55 * wet_band * 0.55);

	ALBEDO = clamp(col, vec3(0.0), vec3(1.0));
	ROUGHNESS = mix(mix(0.84, 0.98, max(slope, soil_rough * 0.6 + rock_patch * 0.4)), 0.42, wet_band * 0.65);
	METALLIC = 0.02;
	SPECULAR = 0.12;
}
