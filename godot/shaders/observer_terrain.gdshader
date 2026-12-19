shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

uniform vec3 u_cam_pos = vec3(0.0, 20000.0, 0.0);
uniform float u_planet_radius = 10000.0;
uniform vec2 u_planet_size = vec2(32000.0, 32000.0);
uniform sampler2D u_mineral_tex : source_color, filter_linear, repeat_disable;
uniform sampler2D u_soil_tex : filter_linear, repeat_disable;
uniform bool u_has_moisture_tex = false;

varying vec3 v_world_pos;
varying vec3 v_world_norm;
varying float v_cam_dist;
varying vec2 v_uv;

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
	float nx00 = mix(n000, n100, u.x);
	float nx10 = mix(n010, n110, u.x);
	float nx01 = mix(n001, n101, u.x);
	float nx11 = mix(n011, n111, u.x);
	return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_cam_dist = distance(u_cam_pos, v_world_pos);
	v_uv = UV;
}

void fragment() {
	vec3 col = max(COLOR.rgb, vec3(0.0));
	vec3 radial_up = normalize(v_world_pos);
	float rel_y = length(v_world_pos) - u_planet_radius;
	float slope = clamp(1.0 - dot(v_world_norm, radial_up), 0.0, 1.0);

	vec2 clamped_uv = clamp(v_uv, vec2(0.0), vec2(1.0));
	vec4 min_tint = texture(u_mineral_tex, clamped_uv);
	vec2 soil = texture(u_soil_tex, clamped_uv).rg;
	float soil_moist = clamp(soil.r, 0.0, 1.0);
	float soil_rough = clamp(soil.g, 0.0, 1.0);

	if (u_has_moisture_tex) {
		col *= exp(-0.38 * soil_moist);
	}

	if (min_tint.a > 0.502) {
		float f_cover = clamp((min_tint.a - 0.5) * 2.0, 0.0, 0.92);
		float land_mask = smoothstep(-2.0, 6.0, rel_y);
		float cliff_mask = 1.0 - smoothstep(0.22, 0.48, slope);
		float canopy_shade = exp(-0.30 * clamp((f_cover - 0.35) / 0.57, 0.0, 1.0));
		col = mix(col, min_tint.rgb * canopy_shade, f_cover * land_mask * cliff_mask * 0.55);
	}

	// Spherical 3D geological cliff strata & macro variation
	vec3 sp = radial_up * 18.0;
	float macro_n = noise3d(sp);
	float strata = sin(rel_y * 0.14 + macro_n * 4.0) * 0.5 + 0.5;
	float cliff_band = smoothstep(0.18, 0.44, slope);
	vec3 basalt_col = col * vec3(0.56, 0.60, 0.66) * mix(0.86, 1.14, strata);
	col = mix(col, basalt_col, cliff_band * 0.65);
	col *= mix(0.92, 1.08, macro_n);

	// Crisp 3D spherical ridged micro-normals at all distances
	float eps = 0.003;
	float r0 = 1.0 - abs(noise3d(radial_up * 24.0) * 2.0 - 1.0);
	float rx = 1.0 - abs(noise3d((radial_up + vec3(eps, 0.0, 0.0)) * 24.0) * 2.0 - 1.0);
	float rz = 1.0 - abs(noise3d((radial_up + vec3(0.0, 0.0, eps)) * 24.0) * 2.0 - 1.0);
	vec3 g = vec3(rx * rx - r0 * r0, 0.0, rz * rz - r0 * r0) * 2.8;
	vec3 n_perturbed = normalize(v_world_norm - (g - v_world_norm * dot(v_world_norm, g)));
	NORMAL = normalize((VIEW_MATRIX * vec4(n_perturbed, 0.0)).xyz);

	float wet_band = 1.0 - smoothstep(-2.0, 6.0, rel_y);
	col *= exp(-0.45 * wet_band * 0.55);

	ALBEDO = clamp(col, vec3(0.0), vec3(1.0));
	ROUGHNESS = mix(mix(0.76, 0.96, max(slope, soil_rough * 0.6)), 0.36, wet_band * 0.70);
	METALLIC = 0.03;
	SPECULAR = 0.16;
}
