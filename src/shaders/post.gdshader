shader_type canvas_item;
render_mode unshaded;
// Everything the head does to the picture: suppression, pain, blood loss, blackouts, stun, night vision.
uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform float suppress = 0.0;
uniform float pain = 0.0;
uniform float pale = 0.0;     // blood loss
uniform float black = 0.0;    // unconscious
uniform float white = 0.0;    // flash
uniform float dizzy = 0.0;
uniform float nvg = 0.0;
uniform float red = 0.0;      // just got hit
uniform float t = 0.0;
uniform float aspect = 1.777;

float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 c = uv - 0.5;
	vec2 cc = c * vec2(aspect, 1.0);
	float r = length(cc);
	uv += vec2(sin(t * 1.7 + uv.y * 9.0), cos(t * 1.3 + uv.x * 7.0)) * 0.006 * dizzy;
	float lod = suppress * 2.6 * smoothstep(0.10, 0.70, r) + dizzy * 2.2 + black * 3.0;
	vec3 col = textureLod(screen_tex, uv, lod).rgb;
	if (dizzy > 0.01) col = mix(col, textureLod(screen_tex, uv + vec2(0.012 * sin(t * 2.0), 0.0) * dizzy, lod).rgb, 0.5);
	float g = dot(col, vec3(0.30, 0.59, 0.11));
	if (nvg > 0.5) {
		float n = hash(floor(SCREEN_UV * vec2(960.0, 540.0)) + floor(t * 30.0)) - 0.5;
		g = pow(max(g, 0.0), 0.72) * 1.35 + n * 0.10;
		col = vec3(0.16, 1.0, 0.34) * g + vec3(0.02, 0.06, 0.03);
		float tube = smoothstep(0.86, 0.62, r); col *= mix(0.05, 1.0, tube);
	}
	col = mix(col, vec3(g), clamp(pale * 0.9 + suppress * 0.35, 0.0, 0.95));
	float vig = smoothstep(0.30, 0.95, r);
	col *= 1.0 - vig * clamp(suppress * 0.85 + pale * 0.7, 0.0, 0.95);
	float beat = 0.6 + 0.4 * sin(t * 7.0);
	col = mix(col, vec3(0.42, 0.03, 0.02), smoothstep(0.32, 0.85, r) * clamp(pain * 0.45 * beat + red * 0.8, 0.0, 0.85));
	col = mix(col, vec3(1.0, 0.98, 0.92), clamp(white, 0.0, 1.0));
	col *= 1.0 - black * smoothstep(-0.05, 0.62 * (1.0 - black) + 0.02, r + black * 0.15) ;
	COLOR = vec4(col, 1.0);
}
