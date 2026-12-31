shader_type spatial;
render_mode unshaded, cull_back, depth_draw_never, shadows_disabled, fog_disabled;
// See-through preview of something that is about to be put down (Zeus).
uniform vec4 col : source_color = vec4(0.45, 0.80, 1.0, 1.0);

void fragment() {
	float rim = pow(1.0 - clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0), 1.6);
	ALBEDO = col.rgb * (0.55 + 0.9 * rim);
	ALPHA = clamp(0.20 + 0.65 * rim, 0.0, 1.0) * col.a;
}
