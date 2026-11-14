shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

uniform vec3 u_cam_pos = vec3(0.0, 100.0, 0.0);
uniform float u_morph_start = 200.0;
uniform float u_morph_end = 400.0;
uniform vec2 u_planet_size = vec2(32000.0, 32000.0);
uniform float u_water_y = 7.425;
uniform sampler2D u_mineral_tex : source_color, filter_linear, repeat_disable;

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
	// Vertex colors in ObserverRelief are authored in sRGB; convert to linear albedo
	// so sand/soil does not over-brighten under physical tonemapping.
	vec3 col = pow(max(COLOR.rgb, vec3(0.0)), vec3(2.2));
	vec4 min_tint = texture(u_mineral_tex, clamp(v_uv, vec2(0.0), vec2(1.0)));
	float slope = clamp(1.0 - v_world_norm.y, 0.0, 1.0);
	float rel_y = v_world_pos.y - u_water_y;
	if (min_tint.a > 0.502) {
		float f_cover = clamp((min_tint.a - 0.5) * 2.0, 0.0, 0.92);
		float land_mask = smoothstep(-2.0, 4.0, rel_y);
		float cliff_mask = 1.0 - smoothstep(0.22, 0.48, slope);
		vec3 canopy_col = mix(min_tint.rgb, min_tint.rgb * 0.72, clamp((f_cover - 0.35) / 0.57, 0.0, 0.55));
		col = mix(col, canopy_col, f_cover * land_mask * cliff_mask);
	} else if (min_tint.a > 0.01) {
		float min_str = clamp(min_tint.a * 2.0, 0.0, 1.0);
		col = mix(col, col * mix(vec3(0.72), min_tint.rgb, 0.80), min_str * 0.45);
	}

	// Smooth non-periodic macro & mid-scale geological variation (no contour stripes)
	float macro_n = value_noise(v_world_pos.xz * 0.0018);
	float mid_n = value_noise(v_world_pos.xz * 0.011);
	float mid_fade = 1.0 - smoothstep(1500.0, 7500.0, v_cam_dist);
	float rock_var = mix(1.0, mix(0.88, 1.12, mid_n), smoothstep(0.15, 0.45, slope) * mid_fade);
	col *= rock_var * mix(0.93, 1.07, macro_n);

	// Close-up tactile micro-grain (fades out cleanly before orbit to avoid moire)
	float close_fade = 1.0 - smoothstep(140.0, 1100.0, v_cam_dist);
	if (close_fade > 0.01) {
		float g1 = value_noise(v_world_pos.xz * 0.35);
		float g2 = value_noise(v_world_pos.xz * 1.65);
		float g3 = value_noise(v_world_pos.xz * 6.50);
		float grain = ((g1 * 0.50 + g2 * 0.32 + g3 * 0.18) - 0.5) * 0.12 * close_fade;
		col = clamp(col + vec3(grain), vec3(0.0), vec3(1.0));
	}

	// Per-pixel wet-sand & shoreline smoothing so coarse LOD triangles never stair-step
	float wet_band = 1.0 - smoothstep(-2.0, 5.5, rel_y);
	col = mix(col, col * vec3(0.74, 0.72, 0.68), wet_band * 0.55);

	ALBEDO = col;
	ROUGHNESS = mix(mix(0.88, 0.96, slope), 0.42, wet_band * 0.65);
	METALLIC = 0.02;
	SPECULAR = 0.12;
}
