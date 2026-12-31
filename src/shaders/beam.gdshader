shader_type spatial;
// The visible shaft of a searchlight: a cone whose rim fades out, brightest near the lamp.
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
uniform float len = 150.0;
uniform float strength = 0.10;
uniform float cut = 150.0;               // where it hits something
uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
varying float along;
void vertex() { along = clamp(0.5 + VERTEX.y / len, 0.0, 1.0); }
void fragment() {
	float rim = abs(dot(normalize(NORMAL), normalize(VIEW)));
	vec4 q = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, texture(depth_tex, SCREEN_UV).r, 1.0);
	float soft = clamp((VERTEX.z - q.z / q.w) * 0.35, 0.0, 1.0);          // no hard line where the shaft meets the ground
	float close = smoothstep(4.0, 60.0, -VERTEX.z) * 0.6 + 0.4 * smoothstep(0.5, 4.0, -VERTEX.z);           // no solid cone right in front of your nose
	ALBEDO = vec3(1.0, 0.95, 0.82) * strength * pow(1.0 - along, 1.7) * smoothstep(0.0, 0.75, rim) * soft * close * (1.0 - smoothstep(cut - 3.0, cut + 1.0, along * len));
}
