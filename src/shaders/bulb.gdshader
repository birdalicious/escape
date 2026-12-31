shader_type spatial;
render_mode cull_back;
// Lamp glass of buildings: white by day, bright at night.
global uniform float night;
uniform vec3 col : source_color = vec3(1.0, 0.95, 0.82);
uniform float glow = 1.6;
void fragment() { ALBEDO = col; ROUGHNESS = 0.25; EMISSION = col * mix(0.10, glow, night); }
