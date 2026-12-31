shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;
global uniform float night;
global uniform float homes_lit;
uniform vec3 tint : source_color = vec3(0.06, 0.10, 0.12);
uniform float alpha_v = 0.42;

instance uniform float house = 0.0;                    // single panes near the camera
varying flat float v_house;
varying vec3 v_at;

void vertex() { v_house = max(INSTANCE_CUSTOM.x, house); v_at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }

void fragment() {
	float f = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	ALBEDO = tint; METALLIC = 0.2; ROUGHNESS = 0.05; SPECULAR = 0.7;
	ALPHA = clamp(alpha_v + f * 0.5, 0.0, 0.95);
	if (v_house > 0.0 && night > 0.25 && v_house < homes_lit + 0.002) { // somebody is still up: far windows glow by themselves
		vec3 c = floor(v_at / vec3(2.6, 2.8, 2.6)); float h = fract(sin(dot(c, vec3(12.99, 78.23, 37.72))) * 43758.55);
		float far = smoothstep(10.0, 45.0, length(VERTEX));               // closer than that the real lamps inside do it
		if (h < 0.72) { EMISSION = far * mix(vec3(1.0, 0.62, 0.28), vec3(1.0, 0.86, 0.62), fract(h * 7.0)) * (0.35 + 0.5 * fract(h * 13.0)) * smoothstep(0.25, 0.6, night); ALPHA = mix(ALPHA, 0.85, far); }
	}
}
