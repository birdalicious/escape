shader_type spatial;
render_mode skip_vertex_transform, blend_mix, depth_draw_never, cull_disabled, shadows_disabled, specular_disabled;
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
	vec2 d = UV * 2.0 - 1.0; float r = length(d); float al = 0.0; vec3 col = v_col.rgb;
	if (v_shape < 0.5) { // soft smoke / dust
		vec4 n = texture(noise_tex, UV * 0.33 + vec2(v_seed * 3.1, v_seed * 5.7 + v_age * 0.05)); vec4 n2 = texture(noise_tex, UV * 0.9 + vec2(v_seed, -v_age * 0.08));
		float body = 1.0 - smoothstep(0.35, 1.0, r + (n.r - 0.5) * 0.95 + (n2.b - 0.5) * 0.35); al = body * (1.0 - smoothstep(0.72, 1.0, r)) * v_col.a;      // whatever the noise says, nothing reaches the edge of the square
		float z = sqrt(max(0.0, 1.0 - min(r * r, 1.0))); vec3 nn = normalize(vec3(d.x, -d.y, z * 0.9 + 0.2) + vec3(n.g - 0.5, n.b - 0.5, 0.0) * 0.9); NORMAL = nn; col *= 0.82 + n2.r * 0.35;
	} else if (v_shape < 1.5) { // solid blobs: clods, goo
		if (r > 0.8 + 0.2 * sin(atan(d.y, d.x) * 3.0 + v_seed * 9.0)) discard; al = v_col.a; NORMAL = normalize(vec3(d.x, -d.y, sqrt(max(0.05, 1.0 - r * r))));
	} else al = (1.0 - smoothstep(0.6, 1.0, r)) * v_col.a;
	al *= smoothstep(0.0, 0.04, v_age) * (1.0 - smoothstep(0.55, 1.0, v_age));
	if (v_shape < 0.5) { // fade against geometry
		float dz = texture(depth_tex, SCREEN_UV).r; vec4 up = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, dz, 1.0); float sd = -up.z / up.w; float me = -VERTEX.z;
		al *= clamp((sd - me) / max(v_size * 0.5, 0.05), 0.0, 1.0) * smoothstep(0.15, 1.2, me);
	}
	ALBEDO = col; ALPHA = al; ROUGHNESS = 1.0; BACKLIGHT = vec3(0.35);
}
