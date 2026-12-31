// Shared surface look for every modelled asset: AO/wear from vertex colour, triplanar grunge and camo.
// COLOR.r = baked AO, COLOR.g = convex edge amount, COLOR.b = height in model (0 bottom .. 1 top)
uniform vec3 base_color : source_color = vec3(0.5);
uniform float metallic_v : hint_range(0, 1) = 0.0;
uniform float roughness_v : hint_range(0, 1) = 0.7;
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform float grunge : hint_range(0, 1) = 0.25;
uniform float wear : hint_range(0, 1) = 0.0;
uniform vec3 wear_color : source_color = vec3(0.45, 0.45, 0.45);
uniform vec3 dust_color : source_color = vec3(0.42, 0.36, 0.26);
uniform float dust : hint_range(0, 1) = 0.0;
uniform int camo_mode = 0; // 0 none, 1 soft blobs (3 colour), 2 small fleck, 3 hard splinter
uniform vec3 camo_a : source_color = vec3(0.2);
uniform vec3 camo_b : source_color = vec3(0.1);
uniform vec3 camo_c : source_color = vec3(0.3);
uniform float camo_scale = 0.35;
uniform float weave = 0.0; // fabric grain
uniform float burn : hint_range(0, 1) = 0.0; // wreck charring

varying vec3 v_lpos;
varying vec3 v_lnrm;

vec4 tri_noise(vec3 p, vec3 n, float s) {
	vec3 w = pow(abs(n), vec3(4.0));
	w /= (w.x + w.y + w.z + 1e-5);
	return texture(noise_tex, p.zy * s) * w.x + texture(noise_tex, p.xz * s + 0.37) * w.y + texture(noise_tex, p.xy * s + 0.71) * w.z;
}

void surface_shade(vec3 vcol, out vec3 alb, out float met, out float rou, out float ao) {
	vec4 lo = tri_noise(v_lpos, v_lnrm, camo_scale);
	vec4 hi = tri_noise(v_lpos, v_lnrm, 2.3);
	vec3 c = base_color;
	if (camo_mode == 1) {
		c = mix(c, camo_a, smoothstep(0.52, 0.545, lo.r));
		c = mix(c, camo_b, smoothstep(0.56, 0.585, lo.g));
		c = mix(c, camo_c, smoothstep(0.66, 0.68, lo.b));
	} else if (camo_mode == 2) {
		vec4 f = tri_noise(v_lpos, v_lnrm, camo_scale * 3.0);
		c = mix(c, camo_a, smoothstep(0.50, 0.53, f.r));
		c = mix(c, camo_b, smoothstep(0.58, 0.60, f.g));
		c = mix(c, camo_c, smoothstep(0.70, 0.72, lo.g));
	} else if (camo_mode == 3) {
		c = mix(c, camo_a, step(0.52, floor(lo.r * 14.0) / 14.0));
		c = mix(c, camo_b, step(0.58, floor(lo.g * 14.0) / 14.0));
	}
	float g = (hi.r - 0.5) * 0.6 + (lo.r - 0.5) * 0.4;
	c *= 1.0 + g * grunge * 1.5;
	c *= 1.0 + (texture(noise_tex, v_lpos.xy * 24.0 + v_lpos.z * 24.0).a - 0.5) * weave;
	float edge = smoothstep(0.35, 0.95, vcol.g) * smoothstep(0.42, 0.62, hi.g + vcol.g * 0.15);
	float w = edge * wear;
	c = mix(c, wear_color, w);
	float d = dust * clamp((1.0 - vcol.b) * 1.3 - 0.35 + (hi.r - 0.5) * 1.2, 0.0, 1.0);
	c = mix(c, dust_color, d);
	float char_n = clamp(burn * 1.5 - (1.0 - lo.g) * 0.6, 0.0, 1.0);
	c = mix(c, vec3(0.018, 0.016, 0.015) + hi.r * 0.03, char_n);
	ao = vcol.r;
	alb = c * mix(0.55, 1.0, ao);
	met = mix(metallic_v, 0.7, w * 0.6) * (1.0 - char_n) * (1.0 - d);
	rou = clamp(mix(roughness_v, 0.45, w * 0.5) + (hi.b - 0.5) * 0.18 + d * 0.3 + char_n * 0.4, 0.04, 1.0);
}
