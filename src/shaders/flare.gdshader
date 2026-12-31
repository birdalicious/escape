shader_type spatial;
render_mode skip_vertex_transform, blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled;
// The glow of a lamp: a soft dot that never gets smaller than about two pixels, so a town at night twinkles from far away.
// custom = phase, 0 steady / 1 blinks / 2 flickers, 1 = only burns at night
global uniform float night;
varying vec4 v_col;

void vertex() {
	vec4 vp = VIEW_MATRIX * vec4(MODEL_MATRIX[3].xyz, 1.0); float d = max(length(vp.xyz), 0.01); float s = length(MODEL_MATRIX[0].xyz); float base = s;
	float on = COLOR.a; if (INSTANCE_CUSTOM.z > 0.5 || INSTANCE_CUSTOM.y > 0.5) on *= smoothstep(0.0, 0.12, night - 0.10 - INSTANCE_CUSTOM.x * 0.2);
	if (INSTANCE_CUSTOM.y > 0.5 && INSTANCE_CUSTOM.y < 1.5) on *= smoothstep(0.55, 0.75, sin(TIME * 2.6 + INSTANCE_CUSTOM.x * 6.28) * 0.5 + 0.5);
	if (INSTANCE_CUSTOM.y > 1.5) on *= 0.8 + 0.2 * sin(TIME * 13.0 + INSTANCE_CUSTOM.x * 40.0);
	s = max(s * mix(0.55, 1.0, smoothstep(3.0, 30.0, d)), d * 3.4 / VIEWPORT_SIZE.y); float far = base / s;            // spread thinner when blown up
	on *= mix(0.35, 1.0, smoothstep(2.0, 25.0, d)) * mix(0.55, 1.0, clamp(far, 0.0, 1.0)) * exp(-d * 0.00022);
	v_col = vec4(COLOR.rgb, on); vp.xyz += normalize(-vp.xyz) * min(0.25, d * 0.3); vp.xy += VERTEX.xy * s;
	POSITION = on > 0.003 ? PROJECTION_MATRIX * vp : vec4(2.0, 2.0, 2.0, 1.0); VERTEX = vp.xyz; NORMAL = vec3(0.0, 0.0, 1.0);
}

void fragment() {
	float r = length(UV * 2.0 - 1.0); float core = exp(-r * r * 42.0) * 2.4; float halo = exp(-r * r * 6.0) * 0.30 * (1.0 - smoothstep(0.7, 1.0, r));
	ALBEDO = mix(v_col.rgb, vec3(1.0, 0.97, 0.9), clamp(core, 0.0, 0.8)) * (core + halo) * v_col.a; ALPHA = 1.0;
}
