shader_type spatial;
render_mode skip_vertex_transform, blend_add, unshaded, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
// Quad stretched from the tail to the head of a round; keeps a minimum width on screen so tracers read at a kilometre.
void vertex() {
	vec3 a = MODEL_MATRIX[3].xyz; vec3 b = a + MODEL_MATRIX[2].xyz;
	vec4 va = VIEW_MATRIX * vec4(a, 1.0); vec4 vb = VIEW_MATRIX * vec4(b, 1.0);
	vec4 v = mix(va, vb, UV.y); vec2 d = normalize(vb.xy / max(-vb.z, 0.2) - va.xy / max(-va.z, 0.2) + vec2(1e-5, 0.0));
	float w = max(MODEL_MATRIX[0].x, -v.z * 0.0011);
	v.xy += vec2(-d.y, d.x) * (UV.x - 0.5) * 2.0 * w; v.xy += d * (UV.y - 0.5) * w * 2.0;
	POSITION = PROJECTION_MATRIX * v; VERTEX = v.xyz;
}
void fragment() {
	float x = abs(UV.x - 0.5) * 2.0; float core = exp(-x * x * 9.0); float along = smoothstep(0.0, 0.7, UV.y);
	ALBEDO = (COLOR.rgb * 2.5 + vec3(core * 1.5)) * core * along; ALPHA = 1.0;
}
