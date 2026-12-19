shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

uniform vec3 u_cam_pos = vec3(0.0, 20000.0, 0.0);
uniform vec2 u_planet_size = vec2(32000.0, 32000.0);
uniform sampler2D u_field_tex : filter_linear, repeat_disable;
uniform vec4 u_shallow_color : source_color = vec4(0.06, 0.46, 0.54, 0.78);
uniform vec4 u_mid_color : source_color = vec4(0.03, 0.20, 0.38, 0.90);
uniform vec4 u_deep_color : source_color = vec4(0.015, 0.07, 0.18, 0.98);
uniform vec3 u_horizon_color : source_color = vec3(0.46, 0.68, 0.86);

varying vec3 v_world_pos;
varying vec3 v_world_norm;

float hash31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float noise3d(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i);
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y),
		mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y),
		u.z
	);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 radial_up = normalize(v_world_pos);
	float cam_dist = distance(u_cam_pos, v_world_pos);
	float ripple_fade = 1.0 - smoothstep(400.0, 6500.0, cam_dist);

	vec3 n = radial_up;
	if (ripple_fade > 0.01) {
		float eps = 0.002;
		vec3 p1 = radial_up * 160.0 + vec3(TIME * 0.25, 0.0, -TIME * 0.18);
		float h0 = noise3d(p1);
		float hx = noise3d(p1 + vec3(eps, 0.0, 0.0));
		float hz = noise3d(p1 + vec3(0.0, 0.0, eps));
		vec3 g = vec3(h0 - hx, 0.0, h0 - hz) * 14.0 * ripple_fade;
		n = normalize(radial_up - (g - radial_up * dot(radial_up, g)));
	}

	float depth_norm = texture(u_field_tex, UV).g;
	vec3 view_dir = normalize(u_cam_pos - v_world_pos);
	float fresnel = pow(1.0 - clamp(dot(n, view_dir), 0.0, 1.0), 3.2);

	vec4 water_col = mix(u_shallow_color, u_mid_color, smoothstep(0.02, 0.32, depth_norm));
	water_col = mix(water_col, u_deep_color, smoothstep(0.32, 0.85, depth_norm));
	vec3 col = mix(water_col.rgb, u_horizon_color * 0.72, fresnel * 0.28);

	float orbit_rough = smoothstep(800.0, 8000.0, cam_dist);
	ALBEDO = col;
	ALPHA = clamp(water_col.a + fresnel * 0.12, 0.72, 0.98);
	ROUGHNESS = mix(mix(0.22, 0.10, fresnel), 0.45, orbit_rough);
	METALLIC = 0.05;
	SPECULAR = mix(0.38, 0.14, orbit_rough);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
}
