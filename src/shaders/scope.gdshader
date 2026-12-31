shader_type canvas_item;
render_mode unshaded;
// Black tube around the picture of a scope, binoculars or periscope.
uniform int shape = 0;        // 0 round scope, 1 binoculars, 2 rounded gun sight, 3 wide periscope
uniform float aspect = 1.777;
uniform vec2 off = vec2(0.0); // eye drift
void fragment() {
	vec2 p = (UV - 0.5) * vec2(aspect, 1.0) - off * 0.25;
	float d;
	if (shape == 0) d = length(p) - 0.455;
	else if (shape == 1) d = min(length(p - vec2(0.27, 0.0)), length(p + vec2(0.27, 0.0))) - 0.43;
	else if (shape == 2) { vec2 q = abs(p) - vec2(0.62, 0.43) + 0.10; d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.10; }
	else { vec2 q = abs(p) - vec2(0.84, 0.33) + 0.06; d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.06; }
	float a = smoothstep(-0.004, 0.004, d);
	float shade = smoothstep(-0.16, 0.0, d) * 0.62;
	COLOR = vec4(vec3(0.0), max(a, shade));
}
