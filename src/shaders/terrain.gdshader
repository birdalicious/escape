shader_type spatial;
render_mode skip_vertex_transform, blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;
#include "terrain_common.gdshaderinc"
uniform float snow_line = 9999.0;
varying vec3 wp;
varying float v_canopy;

void vertex() {
	float cell = length(MODEL_MATRIX[0].xyz); // grid spacing of this ring
	vec2 g = VERTEX.xz; // integer grid units, centred on the ring
	float edge = max(abs(g.x), abs(g.y));
	float m = smoothstep(74.0, 90.0, edge);
	g -= mod(g, 2.0) * m;
	vec2 p = (MODEL_MATRIX * vec4(g.x, 0.0, g.y, 1.0)).xz; vec2 lim = vec2(map_size * 0.5 + 6000.0); p = clamp(p, -lim, lim); // whatever lies beyond the end of the world is squeezed flat onto its edge
	float h = map_height(p);
	float d = distance(p, cam_pos.xz);
	float f = textureLod(ground_tex, map_uv(p), 0.0).r;
	v_canopy = smoothstep(tree_end * 0.80, tree_end * 0.98, d) * smoothstep(0.35, 0.7, f);
	h += v_canopy * 9.0;
	wp = vec3(p.x, h, p.y);
	VERTEX = (VIEW_MATRIX * vec4(wp, 1.0)).xyz;
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	NORMAL = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
}

float hash1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }

void fragment() {
	vec2 p = wp.xz; vec2 uv = map_uv(p); float dist = distance(wp, cam_pos);
	float e = mix(map_cell, map_cell * 4.0, smoothstep(900.0, 3500.0, dist)) / map_size; float s = e * map_size;
	float hl = texture(height_tex, uv - vec2(e, 0.0)).r; float hr = texture(height_tex, uv + vec2(e, 0.0)).r; float hu = texture(height_tex, uv - vec2(0.0, e)).r; float hd = texture(height_tex, uv + vec2(0.0, e)).r;
	vec3 n = normalize(vec3((hl - hr) * h_range, 2.0 * s, (hu - hd) * h_range));
	vec4 g = texture(ground_tex, uv); vec4 r = texture(roads_tex, uv);
	vec4 n1 = texture(noise_tex, p / 870.0); vec4 n2 = texture(noise_tex, p / 143.0); vec4 n3 = texture(noise_tex, p / 23.0); vec4 n4 = texture(noise_tex, p / 3.7);
	float near = 1.0 - smoothstep(18.0, 90.0, dist); float mid = 1.0 - smoothstep(150.0, 700.0, dist);
	float rough = 0.95; float bump = 0.0;
	// --- grass
	vec3 grass = mix(vec3(0.150, 0.215, 0.060), vec3(0.235, 0.265, 0.085), smoothstep(0.35, 0.68, n1.r * 0.55 + n2.g * 0.45));
	grass = mix(grass, vec3(0.330, 0.300, 0.130), smoothstep(0.60, 0.82, n2.r * 0.6 + n1.b * 0.5) * 0.65);
	grass *= 0.74 + 0.52 * mix(0.5, n3.r * 0.55 + n4.b * 0.45, max(mid, 0.25));
	grass = mix(grass, grass * vec3(0.70, 0.62, 0.52), smoothstep(0.62, 0.75, n4.g) * near * 0.5);
	bump = (n4.r - 0.5) * 0.35;
	vec3 col = grass;
	// --- forest floor
	vec3 litter = mix(vec3(0.125, 0.092, 0.050), vec3(0.200, 0.142, 0.070), n4.r) * (0.75 + 0.5 * n3.g); litter = mix(litter, vec3(0.105, 0.145, 0.045), smoothstep(0.52, 0.66, n3.r));
	float fo = smoothstep(0.25, 0.65, g.r + (n3.g - 0.5) * 0.5); col = mix(col, litter, fo);
	vec3 canopy = mix(vec3(0.030, 0.062, 0.022), vec3(0.075, 0.115, 0.034), n3.r * 0.6 + n4.g * 0.4) * (0.55 + 0.9 * n3.b); col = mix(col, canopy, v_canopy);
	// --- fields
	float id = floor(r.a * 255.0 + 0.5);
	if (g.b > 0.05 && id > 0.5) {
		float crop = mod(id * 7.0 + 3.0, 6.0); float an = floor(hash1(id) * 8.0) * 0.3927; vec2 dir = vec2(cos(an), sin(an)); float row = dot(p, dir);
		vec3 fc; float stripe = 0.0; float w = fwidth(row);
		if (crop < 0.5) { fc = vec3(0.225, 0.150, 0.088) * (0.8 + 0.4 * n4.r); stripe = sin(row * 6.2832 / 0.9) * (1.0 - smoothstep(0.2, 0.6, w)); }
		else if (crop < 1.5) { fc = vec3(0.560, 0.430, 0.165) * (0.82 + 0.36 * n3.r); stripe = sin(row * 6.2832 / 3.0) * 0.5 * (1.0 - smoothstep(0.7, 2.0, w)); }
		else if (crop < 2.5) { fc = vec3(0.140, 0.260, 0.060) * (0.8 + 0.4 * n3.g); stripe = sin(row * 6.2832 / 1.5) * (1.0 - smoothstep(0.35, 1.0, w)); }
		else if (crop < 3.5) { fc = vec3(0.480, 0.390, 0.215) * (0.82 + 0.36 * n4.g); stripe = sin(row * 6.2832 / 1.1) * 0.8 * (1.0 - smoothstep(0.25, 0.8, w)); }
		else if (crop < 4.5) { fc = vec3(0.170, 0.225, 0.055) * (0.8 + 0.4 * n3.b); stripe = sin(row * 6.2832 / 2.0) * (1.0 - smoothstep(0.5, 1.4, w)); }
		else fc = vec3(0.230, 0.300, 0.085) * (0.85 + 0.3 * n3.r);
		float tram = (1.0 - smoothstep(0.25, 0.45, abs(mod(row, 18.0) - 9.0) - 0.0)) * (1.0 - smoothstep(2.0, 6.0, w)); // tractor lanes
		fc *= 1.0 + stripe * 0.13; fc = mix(fc, vec3(0.25, 0.18, 0.11), tram * 0.35); bump = mix(bump, stripe * 0.5, near);
		col = mix(col, fc, smoothstep(0.35, 0.65, g.b + (n4.b - 0.5) * 0.25));
	}
	// --- rock and scree
	float steep = smoothstep(0.80, 0.68, n.y + (n3.r - 0.5) * 0.12); float rk = max(smoothstep(0.35, 0.65, g.g + (n3.b - 0.5) * 0.4), steep);
	if (rk > 0.01) {
		vec2 side = abs(n.x) > abs(n.z) ? wp.zy : wp.xy; vec4 r1 = texture(noise_tex, side * vec2(0.045, 0.11)); vec4 r2 = texture(noise_tex, side * vec2(0.23, 0.41));
		vec3 rock = mix(vec3(0.165, 0.158, 0.146), vec3(0.290, 0.274, 0.246), r1.r * 0.6 + r2.g * 0.4); rock *= 0.62 + 0.75 * r2.r; rock = mix(rock, vec3(0.20, 0.22, 0.10), smoothstep(0.60, 0.74, n3.g) * smoothstep(0.55, 0.8, n.y) * 0.7);
		col = mix(col, rock, rk); bump = mix(bump, (r2.r - 0.5) * 1.6, rk); rough = mix(rough, 0.86, rk);
	}
	// --- sand, mud, shore
	float sa = smoothstep(0.30, 0.70, g.a + (n3.r - 0.5) * 0.3); vec3 sand = mix(vec3(0.56, 0.47, 0.30), vec3(0.67, 0.58, 0.40), n3.r) * (0.9 + 0.2 * n4.a); col = mix(col, sand, sa * (1.0 - steep));
	float wet = 1.0 - smoothstep(0.15, 1.1 + n3.g * 0.6, wp.y); col = mix(col, col * vec3(0.52, 0.50, 0.46), wet); rough = mix(rough, 0.45, wet * 0.8); col = mix(col, vec3(0.055, 0.075, 0.065), smoothstep(-0.5, -6.0, wp.y));
	// --- yards and roads
	float yd = smoothstep(0.35, 0.68, r.b + (n3.g - 0.5) * 0.35); vec3 gravel = mix(vec3(0.235, 0.208, 0.168), vec3(0.335, 0.308, 0.260), n4.a * 0.6 + n4.r * 0.4) * (0.82 + 0.3 * n3.r); col = mix(col, gravel, yd * 0.92); bump = mix(bump, (n4.a - 0.5) * 0.6, yd);
	float dt = (128.0 - r.g * 255.0) / 8.0 + (n4.r - 0.5) * 0.55; float dirt = 1.0 - smoothstep(-0.25, 0.35, dt);
	vec3 dc = mix(vec3(0.265, 0.198, 0.128), vec3(0.385, 0.305, 0.205), n4.g * 0.5 + n3.r * 0.5); float mane = smoothstep(-0.95, -1.35, dt); dc = mix(dc, grass * 1.05, mane * 0.75 * smoothstep(0.35, 0.6, n3.g + 0.15)); col = mix(col, dc, dirt); bump = mix(bump, (n4.g - 0.5) * 0.8, dirt);
	float dp = (128.0 - r.r * 255.0) / 8.0; float worn = dp + (n4.g - 0.5) * 0.45 + (n3.b - 0.5) * 0.3; float pave = 1.0 - smoothstep(-0.12, 0.12, worn);
	float should = (1.0 - smoothstep(0.4, 1.7, dp + (n4.r - 0.5))) * (1.0 - pave); col = mix(col, gravel * 0.92, should * 0.8);
	vec3 asph = vec3(0.088, 0.087, 0.086) * (0.80 + 0.42 * n4.a) * (0.86 + 0.3 * n2.r); asph = mix(asph, vec3(0.20, 0.195, 0.185), smoothstep(0.60, 0.80, n3.r) * 0.5); asph = mix(asph, vec3(0.05), smoothstep(0.735, 0.76, n4.b * 0.5 + n3.g * 0.5) * 0.6);
	float line = smoothstep(0.16, 0.10, abs(dp + 0.42)) * smoothstep(0.30, 0.5, n4.r + 0.12) * step(0.5, pave); asph = mix(asph, vec3(0.62, 0.61, 0.56), line * 0.55 * mid);
	col = mix(col, asph, pave); rough = mix(rough, 0.82, pave); bump = mix(bump, (n4.a - 0.5) * 0.25, pave);
	// --- detail normal
	if (near > 0.0) { vec2 dn = vec2(texture(noise_tex, (p + vec2(0.06, 0.0)) / 3.7).r - n4.r, texture(noise_tex, (p + vec2(0.0, 0.06)) / 3.7).r - n4.r); n = normalize(n + vec3(-dn.x, 0.0, -dn.y) * (1.2 + 2.0 * abs(bump)) * near * (1.0 - pave * 0.7)); }
	ALBEDO = clamp(col, 0.0, 1.0); ROUGHNESS = rough; SPECULAR = 0.25; NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	AO = 0.72 + 0.28 * (1.0 - fo * 0.6 * (1.0 - smoothstep(300.0, 900.0, dist))); AO_LIGHT_AFFECT = 0.35;
}
