shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;
// Rubber-hose limbs: a unit tube (y 0..1, radius 1) swept along a quadratic Bezier in local space.
#include "surface_common.gdshaderinc"
instance uniform vec4 hose_a = vec4(0.0, 0.0, 0.0, 0.06); // xyz start, w start radius
instance uniform vec4 hose_b = vec4(0.0, 0.3, 0.0, 0.0);  // xyz control
instance uniform vec4 hose_c = vec4(0.0, 0.6, 0.0, 0.05); // xyz end, w end radius
uniform vec3 tip_color : source_color = vec3(0.5);
uniform float tip_from = 2.0; // t beyond which tip_color is used (short sleeves)
varying float v_t;

void vertex() {
	float t = clamp(VERTEX.y, 0.0, 1.0);
	float bulge = VERTEX.y - t;
	vec3 a = hose_a.xyz; vec3 b = hose_b.xyz; vec3 c = hose_c.xyz;
	vec3 p = mix(mix(a, b, t), mix(b, c, t), t);
	vec3 tan = normalize(mix(b - a, c - b, t) + vec3(1e-5, 0.0, 0.0));
	vec3 ref = abs(tan.y) < 0.92 ? vec3(0.0, 1.0, 0.0) : vec3(0.0, 0.0, 1.0);
	vec3 s = normalize(cross(tan, ref));
	vec3 u = cross(s, tan);
	float r = mix(hose_a.w, hose_c.w, t);
	v_t = t;
	v_lpos = vec3(VERTEX.x * r, t * length(c - a), VERTEX.z * r);
	v_lnrm = NORMAL;
	VERTEX = p + (s * VERTEX.x + u * VERTEX.z) * r + tan * bulge * r;
	NORMAL = normalize(s * NORMAL.x + u * NORMAL.z + tan * NORMAL.y);
}

void fragment() {
	vec3 a; float m; float r; float ao;
	surface_shade(vec3(1.0, 0.0, 0.5), a, m, r, ao);
	if (v_t > tip_from) { a = tip_color; r = 0.4; }
	ALBEDO = a; METALLIC = m; ROUGHNESS = r;
	SPECULAR = 0.4;
	RIM = 0.12; RIM_TINT = 0.6;
}
