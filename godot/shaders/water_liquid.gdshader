shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

varying vec3 v_world_pos;
varying vec3 v_world_norm;
varying vec2 v_uv;

float hash21(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

float noise2d(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);

	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));

	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float capillary_height(vec2 p, float t) {
	// Dual-octave drifting capillary ripples
	vec2 p1 = p * 2.35 + vec2(t * 0.42, -t * 0.31);
	vec2 p2 = p * 5.65 + vec2(-t * 0.68, t * 0.54);
	float w1 = noise2d(p1) * 0.65 + sin(p1.x * 1.6 + p1.y * 1.1) * 0.18;
	float w2 = noise2d(p2) * 0.35 + cos(p2.x * 1.3 - p2.y * 1.7) * 0.12;
	return w1 + w2;
}

float caustic_lattice(vec2 p, float t) {
	vec2 n = floor(p);
	vec2 f = fract(p);
	float d1 = 8.0;
	float d2 = 8.0;

	for (int y = -1; y <= 1; y++) {
		for (int x = -1; x <= 1; x++) {
			vec2 g = vec2(float(x), float(y));
			vec2 rnd = hash22(n + g);
			vec2 offset = 0.5 + 0.38 * sin(t * 1.35 + 6.2831853 * rnd);
			vec2 r = g + offset - f;
			float d = dot(r, r);
			if (d < d1) {
				d2 = d1;
				d1 = d;
			} else if (d < d2) {
				d2 = d;
			}
		}
	}

	float edge = sqrt(d2) - sqrt(d1);
	return pow(1.0 - smoothstep(0.0, 0.26, edge), 2.2);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_uv = UV;
}

void fragment() {
	vec3 wn = normalize(v_world_norm);
	vec2 wp_xz = v_world_pos.xz + vec2(v_world_pos.y * 0.38, -v_world_pos.y * 0.24);

	// Animated dual-octave capillary wave finite-difference normal perturbation
	float eps = 0.035;
	float h0 = capillary_height(wp_xz, TIME);
	float hx = capillary_height(wp_xz + vec2(eps, 0.0), TIME);
	float hz = capillary_height(wp_xz + vec2(0.0, eps), TIME);

	vec3 wave_grad = vec3((hx - h0) / eps, (hz - h0) / eps * 0.35, (hz - h0) / eps);
	vec3 world_bump = wave_grad - wn * dot(wave_grad, wn);
	vec3 view_bump = (VIEW_MATRIX * vec4(world_bump, 0.0)).xyz;
	NORMAL = normalize(NORMAL - view_bump * 0.24);

	// Schlick Fresnel term
	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.5);

	// Animated dual-layer underwater caustic cell lattice
	float c1 = caustic_lattice(v_world_pos.xz * 1.45 + vec2(TIME * 0.16, -TIME * 0.11), TIME);
	float c2 = caustic_lattice(v_world_pos.xz * 1.95 + vec2(-TIME * 0.13, TIME * 0.18), TIME * 0.85);
	float caustics = clamp(c1 * 0.60 + c2 * 0.55, 0.0, 1.0);

	// Rich cerulean water tint + sky reflection + subtle shoreline foam along low UV.x
	vec3 cerulean_base = COLOR.rgb * vec3(0.86, 0.96, 1.06);
	vec3 caustic_glow = vec3(0.24, 0.62, 0.78) * caustics * 0.52;
	vec3 sky_refl = vec3(0.68, 0.86, 0.99);

	float shore_band = 1.0 - smoothstep(0.0, 0.34, v_uv.x);
	float foam_noise = noise2d(v_world_pos.xz * 4.4 + vec2(TIME * 0.55, -TIME * 0.42));
	float shore_foam = shore_band * smoothstep(0.42, 0.82, foam_noise + (1.0 - v_uv.x) * 0.22);

	vec3 water_col = mix(cerulean_base + caustic_glow, sky_refl, fresnel * 0.78);
	water_col = mix(water_col, vec3(0.92, 0.97, 1.0), shore_foam * 0.38);

	ALBEDO = clamp(water_col, vec3(0.0), vec3(1.0));
	ROUGHNESS = 0.06;
	METALLIC = 0.04;
	SPECULAR = 0.9;
	ALPHA = clamp(mix(0.68, 0.94, fresnel), 0.65, 0.95);
}
