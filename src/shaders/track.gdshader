shader_type spatial;
// Tank tracks: UV.y counts links; the vehicle scrolls them through an instance uniform.
instance uniform float scroll = 0.0;
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;

void fragment() {
	float v = fract(UV.y + scroll);
	float u = fract(UV.x * 4.0);
	float face = step(0.25, UV.x) * step(UV.x, 0.5);
	float gap = smoothstep(0.0, 0.10, v) * smoothstep(1.0, 0.90, v);
	float pad = smoothstep(0.16, 0.22, v) * smoothstep(0.84, 0.78, v) * smoothstep(0.05, 0.12, u) * smoothstep(0.95, 0.88, u) * (1.0 - smoothstep(0.42, 0.46, u) * smoothstep(0.58, 0.54, u));
	float n = texture(noise_tex, UV * vec2(1.0, 0.25)).r;
	vec3 steel = mix(vec3(0.10, 0.09, 0.08), vec3(0.24, 0.21, 0.18), n);
	vec3 rubber = vec3(0.035) + n * 0.02;
	ALBEDO = mix(steel, rubber, pad) * mix(0.25, 1.0, gap) * mix(0.6, 1.0, COLOR.r);
	METALLIC = 0.6 * (1.0 - pad) * gap;
	ROUGHNESS = mix(0.55, 0.9, pad);
	NORMAL_MAP_DEPTH = 0.0;
}
