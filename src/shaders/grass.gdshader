shader_type spatial;
render_mode skip_vertex_transform, blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_disabled;
// A fixed cloud of tufts that wraps around the camera; height, density and crop type come from the map textures.
#include "terrain_common.gdshaderinc"
uniform float extent = 70.0; // half size of the wrapped square
uniform float wide = 1.0; // blade width: the far layer has fewer, wider blades
uniform float inner = 0.0; // the far layer starts where the near one thins out
uniform float t_now = 0.0;
varying vec3 v_col; varying float v_h;
float hash1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
void vertex() {
	vec2 o = MODEL_MATRIX[3].xz; vec2 c = cam_pos.xz; vec2 p = o + floor((c - o) / (2.0 * extent) + 0.5) * 2.0 * extent; // nearest copy
	float dist = distance(p, c); vec2 uv = map_uv(p); vec4 g = textureLod(ground_tex, uv, 0.0); vec4 r = textureLod(roads_tex, uv, 0.0); float rnd = INSTANCE_CUSTOM.x; float rnd2 = INSTANCE_CUSTOM.y;
	vec4 n2 = textureLod(noise_tex, p / 23.0, 0.0); vec4 n1 = textureLod(noise_tex, p / 143.0, 0.0);
	float keep = 1.0; float hgt = mix(0.16, 0.52, n2.r * 0.7 + n1.g * 0.3) * mix(0.7, 1.35, rnd); float wid = 1.0; vec3 col = mix(vec3(0.150, 0.225, 0.055), vec3(0.290, 0.310, 0.100), n2.g * 0.6 + rnd2 * 0.4);
	col = mix(col, vec3(0.42, 0.37, 0.17), smoothstep(0.55, 0.85, n1.r * 0.6 + rnd * 0.4) * 0.6);
	float d_road = min(128.0 - r.r * 255.0, 128.0 - r.g * 255.0) / 8.0; if (d_road < 0.35 + rnd * 0.4) keep = 0.0; if (r.b > 0.35 + rnd * 0.4) keep = 0.0;
	if (g.g > 0.3 + rnd * 0.35) keep = 0.0; if (g.a > 0.25 + rnd * 0.3) keep = 0.0; if (g.r > 0.25 && rnd2 > 0.45 - g.r * 0.25) keep = 0.0; if (g.r > 0.3) { col *= 0.72; hgt *= 0.8; }
	float id = floor(r.a * 255.0 + 0.5);
	if (g.b > 0.5 && id > 0.5) {
		float crop = mod(id * 7.0 + 3.0, 6.0); float an = floor(hash1(id) * 8.0) * 0.3927; float row = dot(p, vec2(cos(an), sin(an)));
		if (crop < 0.5) keep = 0.0; else if (crop < 1.5) { hgt = mix(0.75, 0.98, rnd); wid = 1.5; col = mix(vec3(0.60, 0.46, 0.17), vec3(0.72, 0.58, 0.26), rnd2); }
		else if (crop < 2.5) { hgt = mix(0.22, 0.38, rnd); wid = 1.5; col = vec3(0.13, 0.29, 0.06) * (0.8 + 0.4 * rnd2); } else if (crop < 3.5) { hgt = mix(0.08, 0.18, rnd); col = vec3(0.55, 0.45, 0.24) * (0.8 + 0.4 * rnd2); }
		else if (crop < 4.5) { hgt = mix(1.7, 2.25, rnd); wid = 2.6; col = vec3(0.17, 0.29, 0.07) * (0.8 + 0.4 * rnd2); } else hgt *= 1.25;
		if (abs(mod(row, 18.0) - 9.0) < 0.45) keep = 0.0;
	}
	float h = map_height(p); if (h < 0.35) keep = 0.0; hgt *= 1.0 - smoothstep(extent * 0.62, extent * (0.82 + rnd * 0.17), dist);
	if (keep < 0.5 || hgt < 0.03) VERTEX = vec3(0.0, -1e5, 0.0);
	else {
		mat3 rot = mat3(normalize(MODEL_MATRIX[0].xyz), vec3(0.0, 1.0, 0.0), normalize(MODEL_MATRIX[2].xyz)); vec3 v = rot * (VERTEX * vec3(wid * wide * (0.6 + hgt * 0.7), hgt, wid * wide * (0.6 + hgt * 0.7))); float k = VERTEX.y * VERTEX.y;
		float ph = dot(p, vec2(0.21, 0.13)); float w = (sin(t_now * 1.7 + ph) * 0.5 + sin(t_now * 3.7 + ph * 2.3) * 0.25 + 0.35) * hgt * 0.26 * k; v.x += w; v.z += w * 0.45; v.y -= abs(w) * 0.3;
		vec2 away = p - c; float dl = length(away); float push = (1.0 - smoothstep(0.25, 0.75, dl)) * k * 0.35; v.xz += normalize(away + 1e-4) * push; v.y -= push * 0.8; // step on it
		VERTEX = v + vec3(p.x, h - 0.02, p.y) - 0.0; v_h = UV.y; v_col = col;
	}
	NORMAL = vec3(0.0, 1.0, 0.0);
	POSITION = PROJECTION_MATRIX * (VIEW_MATRIX * vec4(VERTEX, 1.0)); NORMAL = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz; VERTEX = (VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
void fragment() { ALBEDO = v_col * mix(0.80, 1.18, v_h); ROUGHNESS = 1.0; BACKLIGHT = v_col * 0.35; NORMAL = normalize(NORMAL); }
