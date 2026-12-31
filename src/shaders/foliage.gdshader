shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_disabled;
// Trees and bushes. Each instance decides for itself which LOD it is drawn with, so there are no visible cell borders.
global uniform vec3 cam_pos;
uniform vec3 color : source_color = vec3(0.2, 0.35, 0.1);
uniform vec3 color2 : source_color = vec3(0.3, 0.4, 0.12);
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform float leaf = 1.0;
uniform float near_d = 0.0;
uniform float far_d = 80.0;
uniform float sway = 1.0;
uniform float t_now = 0.0;
varying vec3 v_l; varying float v_tint; varying vec3 v_n; varying float v_up;

void vertex() {
	vec3 o = MODEL_MATRIX[3].xyz; float d = distance(o, cam_pos);
	if (d < near_d || d >= far_d) VERTEX = vec3(0.0);
	else {
		float ph = o.x * 0.13 + o.z * 0.17; float hgt = clamp(VERTEX.y * 0.09, 0.0, 1.6); vec3 v = VERTEX; v_l = v; v_n = NORMAL;
		float a = sin(t_now * 1.1 + ph) * 0.6 + sin(t_now * 2.3 + ph * 1.7) * 0.3; v.x += a * hgt * hgt * 0.12 * sway; v.z += cos(t_now * 0.9 + ph) * hgt * hgt * 0.07 * sway;
		if (leaf > 0.5) v += NORMAL * sin(t_now * 3.1 + VERTEX.x * 2.0 + VERTEX.z * 2.6 + ph) * 0.035 * sway;
		VERTEX = v; v_tint = fract(sin(dot(o.xz, vec2(12.98, 78.23))) * 43758.5); v_up = COLOR.r;
	}
}
void fragment() {
	vec3 w = abs(v_n); w /= (w.x + w.y + w.z + 1e-4); vec4 n = texture(noise_tex, v_l.zy * 0.35) * w.x + texture(noise_tex, v_l.xz * 0.35) * w.y + texture(noise_tex, v_l.xy * 0.35) * w.z;
	vec3 c = mix(color, color2, clamp(v_tint * 0.7 + (n.g - 0.5) * 1.1, 0.0, 1.0)) * (0.80 + 0.70 * n.r); c *= mix(0.55, 1.08, v_up);
	ALBEDO = c; ROUGHNESS = 0.95; if (leaf > 0.5) { BACKLIGHT = c * 0.55; }
	AO = mix(0.6, 1.0, v_up); AO_LIGHT_AFFECT = 0.2;
}
