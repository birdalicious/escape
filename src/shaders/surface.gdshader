shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;
#include "surface_common.gdshaderinc"

void vertex() {
	v_lpos = VERTEX;
	v_lnrm = NORMAL;
}

void fragment() {
	vec3 a; float m; float r; float ao;
	surface_shade(COLOR.rgb, a, m, r, ao);
	ALBEDO = a; METALLIC = m; ROUGHNESS = r; AO = ao; AO_LIGHT_AFFECT = 0.25;
	SPECULAR = 0.4;
}
