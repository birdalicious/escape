shader_type spatial;
render_mode skip_vertex_transform, blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled, fog_disabled;
// Fire-and-forget sprites: the CPU writes an instance once, its whole life is evaluated here.
// basis columns: x=(size0, size1, life) y=(drag, gravity, spin) z=(shape, fade_in, stretch); custom = velocity.xyz, birth
uniform float now = 0.0;
uniform vec3 wind = vec3(0.0);
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
varying flat float v_shape;
varying flat float v_seed;
varying float v_age;
varying vec4 v_col;
varying flat float v_size;

void vertex() {
	vec3 a = MODEL_MATRIX[0].xyz; vec3 b = MODEL_MATRIX[1].xyz; vec3 c = MODEL_MATRIX[2].xyz;
	float t = now - INSTANCE_CUSTOM.w; float life = max(a.z, 0.001); float k = t / life;
	v_col = COLOR; v_shape = c.x; v_age = k; v_seed = fract(INSTANCE_CUSTOM.w * 7.31 + MODEL_MATRIX[3].x * 1.7 + MODEL_MATRIX[3].z * 2.3);
	if (k < 0.0 || k >= 1.0) { POSITION = vec4(2.0, 2.0, 2.0, 0.0); }
	else {
		float drag = max(b.x, 0.001); float e = (1.0 - exp(-drag * t)) / drag;
		vec3 vel = INSTANCE_CUSTOM.xyz; vec3 p = MODEL_MATRIX[3].xyz + vel * e + wind * max(t - e, 0.0) + vec3(0.0, -b.y * 0.5 * t * t, 0.0);
		float grow = 1.0 - pow(1.0 - k, 2.2); float s = mix(a.x, a.y, grow); v_size = s;
		vec4 vp = VIEW_MATRIX * vec4(p, 1.0); vec2 q = VERTEX.xy;
		if (c.z > 0.0) { // streak along the velocity
			vec3 pv = (VIEW_MATRIX * vec4(vel * exp(-drag * t) + vec3(0.0, -b.y * t, 0.0), 0.0)).xyz; vec2 d = length(pv.xy) > 0.001 ? normalize(pv.xy) : vec2(0.0, 1.0);
			vp.xy += d * q.y * (s + length(pv.xy) * c.z) + vec2(d.y, -d.x) * q.x * s;
		} else {
			float an = v_seed * 6.283 + b.z * t; float ca = cos(an); float sa = sin(an);
			vp.xy += vec2(q.x * ca - q.y * sa, q.x * sa + q.y * ca) * s;
		}
		POSITION = PROJECTION_MATRIX * vp; VERTEX = vp.xyz; NORMAL = vec3(0.0, 0.0, 1.0);
	}
}

void fragment() {
	vec2 d = UV * 2.0 - 1.0; float r = length(d); float al;
	vec4 n = texture(noise_tex, UV * 0.5 + vec2(v_seed * 3.1, v_seed * 5.7 - v_age * 0.3));
	if (v_shape < 0.5) al = (1.0 - smoothstep(0.15, 1.0, r + (n.r - 0.5) * 1.1)) * (1.0 - smoothstep(0.75, 1.0, r)); // flame
	else if (v_shape < 1.5) al = exp(-r * r * 5.0);                         // glow
	else al = 1.0 - smoothstep(0.0, 1.0, r);                                 // spark
	al *= v_col.a * (1.0 - smoothstep(0.25, 1.0, v_age));
	vec3 hot = mix(v_col.rgb, vec3(1.0, 0.85, 0.55), (1.0 - v_age) * al * 0.7);
	ALBEDO = hot * al * 3.2; ALPHA = 1.0;
}

