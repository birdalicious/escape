shader_type spatial;
// Motion-blurred rotor disc.
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;
uniform float radius = 4.0;
uniform float amount = 1.0;
varying vec3 lp;
void vertex() { lp = VERTEX; }
void fragment() {
	float r = length(lp.xz) / radius;
	float a = smoothstep(0.05, 0.2, r) * smoothstep(1.0, 0.97, r) * mix(0.16, 0.07, r) + smoothstep(0.93, 0.96, r) * smoothstep(1.0, 0.985, r) * 0.06;
	ALBEDO = vec3(0.045); ALPHA = a * amount;
}
