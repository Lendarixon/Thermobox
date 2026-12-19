shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;

uniform sampler2D u_albedo_tex : source_color, filter_linear, repeat_enable;
uniform sampler2D u_height_tex : filter_linear, repeat_enable;
uniform float u_cloud_speed = 0.004;
uniform float u_bump_strength = 1.6;

varying vec3 v_obj_pos;
varying vec3 v_obj_norm;

float hash21(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float fbm(vec2 p) {
	float s = 0.0;
	float a = 0.5;
	for (int i = 0; i < 4; i++) {
		s += a * vnoise(p);
		p *= 2.05;
		a *= 0.5;
	}
	return s;
}

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_norm = normalize(NORMAL);
}

void fragment() {
	vec2 uv = UV;
	vec4 alb = texture(u_albedo_tex, uv);
	vec4 hm = texture(u_height_tex, uv);
	float elev = hm.r;
	float land_mask = hm.g; // 1 = land, 0 = ocean

	// Per-pixel relief normal from heightmap + procedural micro-ridges
	vec2 texel = vec2(1.0 / 256.0, 1.0 / 128.0);
	float hx = texture(u_height_tex, uv + vec2(texel.x, 0.0)).r - texture(u_height_tex, uv - vec2(texel.x, 0.0)).r;
	float hy = texture(u_height_tex, uv + vec2(0.0, texel.y)).r - texture(u_height_tex, uv - vec2(0.0, texel.y)).r;
	vec3 n_w = normalize((MODEL_MATRIX * vec4(v_obj_norm, 0.0)).xyz);
	vec3 up_ref = abs(n_w.y) > 0.98 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
	vec3 tang = normalize(cross(up_ref, n_w));
	vec3 bitang = normalize(cross(n_w, tang));
	vec3 bump_n = normalize(n_w - (tang * hx + bitang * hy) * u_bump_strength * land_mask);
	NORMAL = normalize((VIEW_MATRIX * vec4(bump_n, 0.0)).xyz);

	// Procedural wispy planetary cloud bands
	vec2 cuv1 = vec2(uv.x * 6.0 + TIME * u_cloud_speed, uv.y * 3.0);
	vec2 cuv2 = vec2(uv.x * 13.0 - TIME * u_cloud_speed * 0.6, uv.y * 6.5);
	float cld = smoothstep(0.50, 0.80, fbm(cuv1) * 0.65 + fbm(cuv2) * 0.35);
	vec3 col = mix(alb.rgb, vec3(0.95, 0.97, 1.0), cld * 0.58);

	ALBEDO = col;
	ROUGHNESS = mix(mix(0.28, 0.86, land_mask), 0.92, cld * 0.6);
	METALLIC = 0.04;
	SPECULAR = mix(0.45, 0.14, land_mask);
}
