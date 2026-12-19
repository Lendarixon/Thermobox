shader_type sky;

uniform vec3 u_top_color : source_color = vec3(0.02, 0.05, 0.12);
uniform vec3 u_horizon_color : source_color = vec3(0.38, 0.58, 0.80);
uniform vec3 u_ground_color : source_color = vec3(0.015, 0.04, 0.09);
uniform float u_day_factor = 1.0;
uniform float u_sky_energy = 0.72;
uniform float u_space_factor = 0.0;

float hash31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

void sky() {
	vec3 dir = normalize(EYEDIR);
	float elev = dir.y;

	// Rayleigh horizon scattering + deep cosmic zenith (transitions to full deep space in KSP orbit)
	float horiz_band = pow(1.0 - clamp(abs(elev), 0.0, 1.0), 4.2);
	float up_t = smoothstep(0.0, 0.55, max(elev, 0.0));
	vec3 space_col = vec3(0.006, 0.010, 0.024);
	vec3 zenith_col = mix(space_col, u_top_color * 0.65, u_day_factor * 0.55 * (1.0 - u_space_factor));
	vec3 sky_col = mix(u_horizon_color, zenith_col, up_t);
	sky_col = mix(sky_col, u_horizon_color * 1.12, horiz_band * 0.45 * u_day_factor);

	if (elev < 0.0) {
		sky_col = mix(u_horizon_color * 0.45, u_ground_color, smoothstep(0.0, 0.35, -elev));
	}
	sky_col = mix(sky_col, space_col, u_space_factor);

	// Crisp procedural starfield visible in upper zenith, night, and full orbital space
	float star_vis = clamp(max(u_space_factor, (1.0 - u_day_factor * 0.65) * smoothstep(0.02, 0.35, elev)), 0.0, 1.0);
	if (star_vis > 0.02) {
		vec3 grid = floor(dir * 260.0);
		float h = hash31(grid);
		if (h > 0.992) {
			vec3 cell_c = normalize(grid + 0.5);
			float d = length(dir - cell_c) * 260.0;
			float twinkle = smoothstep(0.45, 0.0, d) * ((h - 0.992) / 0.008);
			sky_col += vec3(0.85, 0.92, 1.0) * twinkle * star_vis * 1.35;
		}
	}

	// Crisp solar disc
	if (LIGHT0_ENABLED) {
		float sun_dot = max(dot(dir, normalize(LIGHT0_DIRECTION)), 0.0);
		float sun_disc = smoothstep(0.99965, 0.99992, sun_dot);
		float sun_halo = pow(sun_dot, 96.0) * 0.35;
		sky_col += LIGHT0_COLOR * (sun_disc * 2.2 + sun_halo) * u_day_factor;
	}

	COLOR = sky_col * max(u_sky_energy, 0.25);
}
