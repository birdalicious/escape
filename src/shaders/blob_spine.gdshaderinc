// Bends anything wrapped around a blob's body along a circular-arc spine.
// spine = (base tilt, top tilt, stretch, width) - angles in radians, 0 = upright, + = forward.
instance uniform vec4 spine = vec4(0.0, 0.0, 1.0, 1.0);
const float BLOB_BASE = 0.36; // pelvis height in model space
const float BLOB_LEN = 1.44;  // pelvis to crown

void blob_bend(inout vec3 v, inout vec3 n) {
	float t = (v.y - BLOB_BASE) / BLOB_LEN;
	float d = spine.y - spine.x;
	float ang = spine.x + d * t;
	float len = BLOB_LEN * spine.z;
	vec2 p;
	if (abs(d) < 0.002) p = vec2(sin(ang), cos(ang)) * t * len;
	else p = (len / d) * vec2(cos(spine.x) - cos(ang), sin(ang) - sin(spine.x));
	float f = -v.z * spine.w;
	float ca = cos(ang); float sa = sin(ang);
	vec2 q = p + f * vec2(ca, -sa);
	v = vec3(v.x * spine.w, BLOB_BASE + q.y, -q.x);
	float nf = -n.z;
	n = normalize(vec3(n.x, n.y * ca - nf * sa, -(n.y * sa + nf * ca)));
}
