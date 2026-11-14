shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

uniform vec3 u_cam_pos = vec3(0.0, 100.0, 0.0);
uniform vec2 u_planet_size = vec2(32000.0, 32000.0);
uniform sampler2D u_field_tex : filter_linear, repeat_disable;
uniform vec4 u_shallow_color : source_color = vec4(0.08, 0.40, 0.52, 0.72);
uniform vec4 u_mid_color : source_color = vec4(0.04, 0.22, 0.40, 0.88);
uniform vec4 u_deep_color : source_color = vec4(0.015, 0.08, 0.20, 0.97);
uniform vec3 u_horizon_color : source_color = vec3(0.46, 0.68, 0.86);

varying vec3 v_world_pos;

float hash21(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float noise2d(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float cam_dist = distance(u_cam_pos, v_world_pos);
	float ripple_fade = 1.0 - smoothstep(180.0, 1800.0, cam_dist);
	vec3 n = vec3(0.0, 1.0, 0.0);
	if (ripple_fade > 0.01) {
		float eps = 0.28;
		vec2 p = v_world_pos.xz * 0.42;
		float h0 = noise2d(p + vec2(TIME * 0.25, -TIME * 0.18));
		float hx = noise2d(p + vec2(eps, 0.0) + vec2(TIME * 0.25, -TIME * 0.18));
		float hz = noise2d(p + vec2(0.0, eps) + vec2(TIME * 0.25, -TIME * 0.18));
		n = normalize(vec3((h0 - hx) * 0.30 * ripple_fade, 1.0, (h0 - hz) * 0.30 * ripple_fade));
	}

	// Sample physical water depth from field texture inside planet bounds
	vec2 p_uv = v_world_pos.xz / max(u_planet_size, vec2(1.0));
	float in_bounds = step(0.0, p_uv.x) * step(p_uv.x, 1.0) * step(0.0, p_uv.y) * step(p_uv.y, 1.0);
	float depth_norm = 0.85;
	if (in_bounds > 0.5) {
		depth_norm = texture(u_field_tex, clamp(p_uv, vec2(0.0), vec2(1.0))).g;
		// Smoothly deepen near planet edges
		vec2 edge_d = min(p_uv, vec2(1.0) - p_uv);
		float edge_f = smoothstep(0.0, 0.14, min(edge_d.x, edge_d.y));
		depth_norm = mix(0.92, depth_norm, edge_f);
	}

	vec3 view_dir = normalize(u_cam_pos - v_world_pos);
	float fresnel = pow(1.0 - clamp(dot(n, view_dir), 0.0, 1.0), 3.2);

	vec4 water_col = mix(u_shallow_color, u_mid_color, smoothstep(0.015, 0.30, depth_norm));
	water_col = mix(water_col, u_deep_color, smoothstep(0.30, 0.85, depth_norm));

	// Smooth shoreline feather & subtle foam from height-level intersection (fades out at orbit)
	float shore_fade = smoothstep(0.0, 0.026, depth_norm);
	float foam_dist_fade = 1.0 - smoothstep(250.0, 2200.0, cam_dist);
	float foam_band = smoothstep(0.0, 0.006, depth_norm) * (1.0 - smoothstep(0.006, 0.028, depth_norm)) * in_bounds;
	float foam_n = noise2d(v_world_pos.xz * 0.22 + vec2(TIME * 0.12, -TIME * 0.09));
	float foam = foam_band * smoothstep(0.42, 0.82, foam_n) * 0.42 * foam_dist_fade;

	vec3 col = mix(water_col.rgb, vec3(0.84, 0.91, 0.95), foam);
	col = mix(col, u_horizon_color * 0.75, fresnel * 0.36);

	float orbit_rough = smoothstep(450.0, 5500.0, cam_dist);
	ALBEDO = col;
	float final_alpha = clamp((water_col.a + fresnel * 0.14) * shore_fade + foam * 0.35, 0.0, 0.98);
	ALPHA = mix(final_alpha, 1.0, 1.0 - in_bounds);
	ROUGHNESS = mix(mix(0.22, 0.08, fresnel), 0.44, orbit_rough);
	METALLIC = 0.04;
	SPECULAR = mix(0.65, 0.28, orbit_rough);
	NORMAL = (VIEW_MATRIX * vec4(n, 0.0)).xyz;
}
