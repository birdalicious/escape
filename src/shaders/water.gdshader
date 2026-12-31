shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "terrain_common.gdshaderinc"
uniform float level = 0.0;
uniform float t_now = 0.0;
varying vec3 wp;
void vertex() { wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	float d = distance(wp, cam_pos); vec2 p = wp.xz; float t = t_now;
	vec2 a = texture(noise_tex, p / 17.0 + t * vec2(0.013, 0.006)).rg - 0.5; vec2 b = texture(noise_tex, p / 7.3 - t * vec2(0.011, 0.017)).gb - 0.5; vec2 c = texture(noise_tex, p / 71.0 + t * vec2(0.004, -0.003)).rb - 0.5;
	float k = 1.0 - smoothstep(60.0, 1600.0, d) * 0.72; vec3 n = normalize(vec3((a.x + b.x * 0.7 + c.x) * 0.34 * k, 1.0, (a.y + b.y * 0.7 + c.y) * 0.34 * k));
	float ground = map_height(p); float depth = level - ground; bool in_map = max(abs(p.x), abs(p.y)) < map_size * 0.5; if (!in_map) depth = 40.0;
	vec3 deep = vec3(0.018, 0.062, 0.078); vec3 shallow = vec3(0.085, 0.215, 0.200); vec3 col = mix(shallow, deep, smoothstep(0.3, 9.0, depth));
	float lap = sin(depth * 7.0 - t * 1.6 + a.x * 9.0) * 0.5 + 0.5; float foam = (1.0 - smoothstep(0.0, 0.9, depth)) * smoothstep(0.42, 0.7, texture(noise_tex, p / 3.1 + a * 0.2).r * 0.7 + lap * 0.4);
	col = mix(col, vec3(0.80, 0.84, 0.84), foam * 0.8);
	ALBEDO = col; ROUGHNESS = mix(0.07, 0.28, smoothstep(100.0, 3000.0, d)); METALLIC = 0.0; SPECULAR = 0.55; NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz) * (FRONT_FACING ? 1.0 : -1.0);
	ALPHA = clamp(0.35 + depth * 0.28 + foam, 0.0, 0.97) * smoothstep(-0.05, 0.12, depth);
}
