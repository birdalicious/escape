shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_test_disabled, shadows_disabled, fog_disabled;
// Collimated red dot: the mark stays on the bore axis at infinity no matter where the eye is.
uniform bool holo = false;
uniform float brightness = 1.7;
varying vec3 v_view;
varying mat3 v_mv;

void vertex() {
	v_view = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_mv = mat3(MODELVIEW_MATRIX);
}

void fragment() {
	vec3 d = normalize(v_view);
	vec3 l = normalize(inverse(v_mv) * d);     // view ray in sight space, -Z = bore axis
	vec2 a = l.xy / max(-l.z, 0.001) * 1000.0; // milliradians
	float r = length(a); float px = max(fwidth(a.x), 0.05);     // never thinner than a pixel or so
	float m = 0.0; float halo = 0.0;
	if (holo) {
		float ring = smoothstep(0.75 + px, 0.75 - px * 0.3, abs(r - 10.0));
		float tick = step(8.0, r) * step(r, 14.0) * max(smoothstep(0.6 + px, 0.5, abs(a.x)), smoothstep(0.6 + px, 0.5, abs(a.y)));
		m = max(max(ring, tick), smoothstep(1.5 + px, 1.3, r)); halo = exp(-abs(r - 10.0) * 0.7) * 0.22;
	} else { m = smoothstep(2.1 + px, 1.9, r); halo = exp(-r * 0.32) * 0.35; }
	ALBEDO = mix(vec3(1.0, 0.03, 0.02), vec3(1.0, 0.20, 0.10), smoothstep(0.5, 1.0, m)) * brightness;
	ALPHA = clamp(max(m, halo), 0.0, 1.0);
}
