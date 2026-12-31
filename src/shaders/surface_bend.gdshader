shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;
#include "surface_common.gdshaderinc"
#include "blob_spine.gdshaderinc"
// First person: hides everything above this model height so you do not see the inside of your own head.
instance uniform float clip_above = 100.0;
varying float v_h;

void vertex() {
	v_lpos = VERTEX;
	v_lnrm = NORMAL;
	v_h = VERTEX.y;
	blob_bend(VERTEX, NORMAL);
}

void fragment() {
	if (v_h > clip_above) discard;
	vec3 a; float m; float r; float ao;
	surface_shade(COLOR.rgb, a, m, r, ao);
	ALBEDO = a; METALLIC = m; ROUGHNESS = r; AO = ao; AO_LIGHT_AFFECT = 0.25;
	SPECULAR = 0.4;
	RIM = 0.12; RIM_TINT = 0.6;
}
