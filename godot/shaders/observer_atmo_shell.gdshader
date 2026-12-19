shader_type spatial;
render_mode blend_add, depth_draw_never, cull_front, unshaded;

uniform vec3 u_sky_color : source_color = vec3(0.35, 0.62, 0.95);
uniform vec3 u_sun_dir = vec3(0.0, 1.0, 0.0);

varying vec3 v_world_norm;
varying vec3 v_world_pos;

void vertex() {
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 view_dir = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	// Back-face Fresnel creates a soft glowing atmospheric limb around the sphere
	float ndv = clamp(dot(-v_world_norm, view_dir), 0.0, 1.0);
	float rim = pow(clamp(1.0 - ndv, 0.0, 1.0), 2.8) * smoothstep(0.0, 0.35, ndv);
	float sun_lit = smoothstep(-0.22, 0.45, dot(v_world_norm, normalize(u_sun_dir)));
	vec3 atmo = u_sky_color * rim * (0.14 + 1.15 * sun_lit);
	ALBEDO = atmo;
	ALPHA = clamp(rim * (0.18 + 0.72 * sun_lit), 0.0, 0.85);
}
