shader_type sky;
render_mode use_half_res_pass;
uniform vec3 top : source_color = vec3(0.16, 0.34, 0.66);
uniform vec3 horizon : source_color = vec3(0.62, 0.72, 0.80);
uniform vec3 ground : source_color = vec3(0.30, 0.31, 0.28);
uniform vec3 sun_col : source_color = vec3(1.0, 0.93, 0.80);
uniform vec3 cloud_lit : source_color = vec3(1.0, 0.98, 0.95);
uniform vec3 cloud_dark : source_color = vec3(0.52, 0.57, 0.64);
uniform float cover = 0.45;
uniform float night = 0.0;
uniform float t_now = 0.0;
uniform vec3 sun_dir = vec3(0.4, 0.6, 0.3);
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform sampler2D cloud_tex : repeat_enable, filter_linear_mipmap;
const float THICK = 0.55; // height of the cloud layer in units of its altitude
// How high the clouds stand above their flat base at `p` (0 = blue sky, 1 = tallest heap).
float heap(vec2 p, float fine) {
	vec4 a = texture(cloud_tex, p * 0.112); float g2 = texture(cloud_tex, p * 0.047 + 0.61).g; float m = smoothstep(0.80 - cover * 0.86, 1.30 - cover * 0.86, a.r + (texture(cloud_tex, p * 0.031 + 0.37).r - 0.5) * 0.35);
	float h = m * (0.30 + a.g * 0.62 + g2 * 0.50) - (1.0 - a.g) * (1.0 - m) * 0.45; return h - (1.0 - texture(cloud_tex, p * 0.21 + 0.4).b) * fine * (0.42 - 0.22 * m);
}
void sky() {
	vec3 d = EYEDIR; float up = max(d.y, 0.0); vec3 s = normalize(sun_dir); float sd = max(dot(d, s), 0.0); vec4 cl = vec4(0.0);
	if ((AT_HALF_RES_PASS || AT_CUBEMAP_PASS) && up > 0.005) {
		// walk up through the layer; the added constant bends it down to the horizon like a round earth does
		vec2 dir = d.xz / (up + 0.085); vec2 wind = t_now * vec2(0.0036, 0.0015); int n = AT_CUBEMAP_PASS ? 5 : 14; float a = 0.0; vec3 c = vec3(0.0); vec2 toward = s.xz / max(s.y, 0.30) * 0.16;
		vec2 px = floor(FRAGCOORD.xy); float jit = AT_CUBEMAP_PASS ? 0.5 : 0.5 + 0.7 * (fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453) - 0.5);          // a different start for each pixel hides the steps
		for (int i = 0; i < n && a < 0.97; i++) {
			float y = (float(i) + jit) / float(n); vec2 p = dir * (1.0 + y * THICK) + wind; float h = heap(p, 0.75); float inside = smoothstep(0.0, 0.16, h - y * 0.92); if (inside <= 0.0) continue;
			float shade = max(heap(p + toward, 0.3) - y * 0.75, 0.0) + max(heap(p + toward * 2.4, 0.0) - y * 0.75 - 0.25, 0.0) * 0.7; float lit = exp(-shade * 1.75) * 0.80 + 0.20 * y; lit = mix(lit, 1.0, (1.0 - smoothstep(0.0, 0.42, h)) * 0.55);
			vec3 k = mix(cloud_dark, cloud_lit, clamp(lit, 0.0, 1.0)); k += sun_col * pow(sd, 9.0) * 0.45 * exp(-shade * 2.2) * (1.0 - night); float q = inside * (AT_CUBEMAP_PASS ? 0.62 : 0.53) * (1.0 - a); c += k * q; a += q;
		}
		float veil = texture(cloud_tex, dir * 0.16 + wind * 0.35 + 0.2).a; veil = smoothstep(0.35, 1.0, veil) * 0.42 * (1.0 - a); c += cloud_lit * 0.96 * veil; a += veil;
		if (a > 0.0) c /= a;
		c *= mix(vec3(1.0), vec3(0.055, 0.070, 0.105), night); float far = smoothstep(0.0, 0.26, up); c = mix(horizon * 1.03, c, far * 0.82 + 0.18); cl = vec4(c, min(a * 1.06, 1.0) * smoothstep(0.004, 0.085, up));
	}
	if (AT_HALF_RES_PASS) { COLOR = cl.rgb * cl.a; ALPHA = cl.a; }
	else {
		if (!AT_CUBEMAP_PASS) { cl = HALF_RES_COLOR; if (cl.a > 0.001) cl.rgb /= cl.a; }
		vec3 c = mix(horizon, top, pow(up, 0.52)); c += sun_col * (pow(sd, 6.0) * 0.10 + pow(sd, 90.0) * 0.22) * (1.0 - night);
		if (night > 0.0 && up > 0.0) { vec2 q = d.xz / (d.y + 0.35) * 9.0; float st = smoothstep(0.985, 1.0, texture(noise_tex, q * 0.37).a * texture(noise_tex, q * 0.11 + 0.2).a * 1.25); c += vec3(0.8, 0.85, 1.0) * st * night * smoothstep(0.02, 0.3, up); }
		if (!AT_CUBEMAP_PASS) c += sun_col * smoothstep(0.99955, 0.99975, sd) * mix(14.0, 1.4, night);
		c = mix(c, cl.rgb, cl.a); if (d.y < 0.0) c = mix(horizon, ground, smoothstep(0.0, -0.10, d.y));
		COLOR = c;
	}
}
