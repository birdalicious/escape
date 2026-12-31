shader_type canvas_item;
// The land of the paper map: tints, relief, contour lines, water. Roads and houses are drawn on top as shapes.
uniform sampler2D height_tex : filter_linear, repeat_disable; uniform sampler2D ground_tex : filter_linear, repeat_disable; uniform sampler2D ids_tex : filter_nearest, repeat_disable;
uniform vec2 tile = vec2(0.0); uniform float tiles = 2.0; uniform float map_size = 15360.0; uniform float h_min = 0.0; uniform float h_range = 100.0; uniform float px = 3.75;
uniform vec4 lakes[32]; uniform int lake_n = 0;

float one(vec2 uv) { return h_min + texture(height_tex, uv).r * h_range; }
float hgt(vec2 uv) { float e = 0.9 * px / map_size; return one(uv) * 0.36 + (one(uv + vec2(e, 0.0)) + one(uv - vec2(e, 0.0)) + one(uv + vec2(0.0, e)) + one(uv - vec2(0.0, e))) * 0.16; }
vec3 rgb(float r, float g, float b) { return vec3(r, g, b) / 255.0; }

void fragment() {
	vec2 uv = (tile + UV) / tiles; float e = px / map_size; vec2 at = (uv - 0.5) * map_size;
	float y = hgt(uv); vec2 g = vec2(hgt(uv + vec2(e, 0.0)) - hgt(uv - vec2(e, 0.0)), hgt(uv + vec2(0.0, e)) - hgt(uv - vec2(0.0, e))) * 0.5; float gl = max(length(g), 0.012);
	vec4 m = texture(ground_tex, uv); float id = floor(texture(ids_tex, uv).a * 255.0 + 0.5); vec3 c = rgb(244.0, 238.0, 219.0);
	float has = step(0.5, id); c = mix(c, mix(rgb(249.0, 232.0, 178.0), rgb(240.0, 226.0, 160.0), mod(id * 37.0, 5.0) / 4.0), clamp((m.b - 0.35) / 0.3, 0.0, 1.0) * has * 0.85); c = mix(c, rgb(206.0, 186.0, 128.0), clamp(1.0 - abs(m.b - 0.5) * 5.0, 0.0, 1.0) * has * 0.5);
	c = mix(c, rgb(187.0, 214.0, 157.0), clamp((m.r - 0.30) / 0.25, 0.0, 1.0) * 0.95); c = mix(c, rgb(126.0, 168.0, 104.0), clamp(1.0 - abs(m.r - 0.42) * 6.0, 0.0, 1.0) * 0.55);
	c = mix(c, rgb(206.0, 201.0, 192.0), clamp((m.g - 0.3) / 0.4, 0.0, 1.0) * 0.8); if (y < 4.0) c = mix(c, rgb(246.0, 226.0, 170.0), clamp((m.a - 0.45) / 0.3, 0.0, 1.0) * 0.8);
	vec2 s = g / px; c *= 1.0 + clamp((s.x + s.y) * 0.5 / sqrt(1.0 + dot(s, s)), -0.24, 0.16) * 0.55;
	float k = round(y / 10.0); if (k > 0.5) { bool bold = mod(k, 5.0) < 0.5; float d = abs(y - k * 10.0) / gl; float a = clamp((bold ? 0.95 : 0.5) + 0.5 - d, 0.0, 1.0) * (bold ? 1.0 : 0.62 * (gl < 2.6 ? 1.0 : max(0.25, 1.0 - (gl - 2.6) * 0.4))); c = mix(c, rgb(178.0, 124.0, 82.0), a * 0.85); }
	float shore = abs(y) / gl; bool wet = y < 0.0;
	if (wet) { float dep = min(-y, 40.0); float q = (smoothstep(1.6, 2.4, dep) + smoothstep(4.6, 5.4, dep) + smoothstep(9.6, 10.4, dep) + smoothstep(19.6, 20.4, dep) + smoothstep(29.6, 30.4, dep)) / 5.0; c = mix(rgb(199.0, 226.0, 238.0), rgb(134.0, 178.0, 208.0), q); }
	for (int i = 0; i < lake_n; i++) if (distance(at, lakes[i].xy) < lakes[i].w && y < lakes[i].z + gl * 1.5) { shore = min(shore, abs(y - lakes[i].z) / gl); if (y < lakes[i].z) c = rgb(186.0, 217.0, 234.0); }
	c = mix(c, rgb(74.0, 122.0, 160.0), clamp(1.5 - shore, 0.0, 1.0) * 0.9 * (gl > 0.0125 ? 1.0 : 0.0)); COLOR = vec4(c, 1.0);
}
