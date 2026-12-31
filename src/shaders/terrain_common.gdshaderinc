// Shared by terrain, grass and trees.
global uniform vec3 cam_pos;
uniform sampler2D height_tex : filter_linear, repeat_disable;
uniform sampler2D ground_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D roads_tex : filter_linear, repeat_disable;
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap_anisotropic;
uniform float map_size = 15360.0;
uniform float map_cell = 3.75;
uniform float h_min = 0.0;
uniform float h_range = 100.0;
uniform float tree_end = 2800.0;

vec2 map_uv(vec2 p) { return p / map_size + 0.5; }
float map_height(vec2 p) { return h_min + textureLod(height_tex, map_uv(p), 0.0).r * h_range; }
