shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

// Per-cell climate layer for the Observer (W23).
// One quad per simulation cell, positioned by the caller at the cell's ground
// height. Every visual decision comes from the `climate_overlay` fields:
//   COLOR.r = cloud condensate mixing ratio q_cloud (kg liquid / kg dry air)
//   COLOR.g = precipitation rate precip_mm
//   COLOR.b = fire heat J/m^2
//   COLOR.a = flash energy J (lightning strike in this cell)
// The alpha is the optical depth of the layer for that cell: cloud cover is
// read as a fraction of a saturation scale, rain as its own thickness, fire as
// a glow. Nothing here knows what a "biome" is.

uniform float u_cloud_sat = 1.0e-4;   // q_cloud at which the cell reads as overcast
uniform float u_precip_sat_mm = 2.0;  // precip_mm at which the rain layer is opaque
uniform float u_fire_sat_J = 2.0e8;   // fire heat at which the glow saturates
uniform float u_flash_sat_J = 5.0e8;  // flash energy at which a strike reads white
uniform float u_cloud_alpha = 0.72;
uniform float u_rain_alpha = 0.55;
uniform float u_fire_alpha = 0.85;
uniform float u_flash_alpha = 0.95;
uniform float u_cloud_lift_m = 420.0;
uniform float u_edge_soft = 0.16;

varying vec2 v_local;   // 0..1 quad coordinates
varying vec4 v_data;

void vertex() {
	// Quads are authored flat in local space (x/z = 0..1 cell, y = 0); the
	// instance transform puts them on the ground. Cloud cells sit higher,
	// scaled by how much condensate the cell holds.
	vec3 v = VERTEX;
	v.y += u_cloud_lift_m * clamp(COLOR.r / u_cloud_sat, 0.0, 1.0);
	VERTEX = v;
	v_local = UV;
	v_data = COLOR;
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void fragment() {
	// Soft cell edges so neighbouring cells blend instead of tiling.
	vec2 e = min(v_local, 1.0 - v_local);
	float edge = smoothstep(0.0, u_edge_soft, min(e.x, e.y));

	float cloud = clamp(v_data.r / u_cloud_sat, 0.0, 1.0);
	float rain = clamp(v_data.g / u_precip_sat_mm, 0.0, 1.0);
	float fire = clamp(v_data.b / u_fire_sat_J, 0.0, 1.0);
	float flash = clamp(v_data.a / u_flash_sat_J, 0.0, 1.0);

	// Cloud body: broken structure from value noise, denser where condensate is high.
	float n = vnoise(v_local * 5.0 + vec2(cloud * 7.0, rain * 3.0));
	float cloud_mass = cloud * smoothstep(0.15, 0.95, n * 0.55 + cloud * 0.75);
	vec3 cloud_col = mix(vec3(0.80, 0.83, 0.88), vec3(0.55, 0.58, 0.66), cloud);

	// Rain: cooler, darker veil under the cloud, streaked.
	vec3 rain_col = vec3(0.42, 0.52, 0.66);
	float streak = 0.75 + 0.25 * sin((v_local.y * 40.0) + n * 6.0);

	// Fire: warm glow from the ground.
	vec3 fire_col = mix(vec3(0.95, 0.42, 0.12), vec3(1.0, 0.86, 0.45), fire);

	vec3 col = cloud_col;
	float a = cloud_mass * u_cloud_alpha;
	col = mix(col, rain_col, rain);
	a = max(a, rain * u_rain_alpha * streak * edge);
	col = mix(col, fire_col, fire);
	a = max(a, fire * u_fire_alpha * edge);

	// Lightning: a strike in this cell floods the layer white.
	col = mix(col, vec3(1.0, 0.98, 0.92), flash);
	a = max(a, flash * u_flash_alpha * edge);

	ALBEDO = col;
	ALPHA = clamp(a * edge, 0.0, 1.0);
}
