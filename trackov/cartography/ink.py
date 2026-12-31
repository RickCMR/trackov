"""Turns what the camera saw into a drawing.

Three looks. The plan: buildings are enamel plates with their rooms cut open, on a quiet green
ground. The aerial: the game's own surfaces from above, with sunlight and shadows. The inside:
that same photo with the roofs off, one floor at a time.
"""

from __future__ import annotations

import moderngl
import numpy as np

from .camera import Camera

VERTEX = """
#version 430
const vec2 corner[3] = vec2[3](vec2(-1, -1), vec2(3, -1), vec2(-1, 3));
out vec2 at;
void main() { gl_Position = vec4(corner[gl_VertexID], 0.0, 1.0); at = gl_Position.xy * 0.5 + 0.5; }
"""

COMMON = """
#version 430
in vec2 at; out vec4 ink;
uniform sampler2D topShape, topHeight, topColour, cutShape, cutHeight, strokes, solid;
uniform sampler2D fields;    // soil height, floor of this level, indoors, inside the playable area
uniform vec4 lot;            // where this tile sits in the fields: offset and size, 0 to 1
uniform float metre;         // pixels in one metre
uniform float interval;      // metres between contour lines
const int GROUND = 1, GRASS = 2, WOODS = 3, SAND = 4, ROCK = 5, GRAVEL = 6, ROAD = 10, RAIL = 11, WATER = 12, PAVED = 13, BUILDING = 20,
  WALL = 21, GLASS = 22, DOOR = 23, CONTAINER = 30, VEHICLE = 31, PROP = 32, FENCE = 33, TREE = 40, BUSH = 41;
vec3 hex(int c) { return vec3((c >> 16) & 255, (c >> 8) & 255, c & 255) / 255.0; }
int kind(sampler2D s, ivec2 p) { return int(texelFetch(s, p, 0).a * 255.0 + 0.5); }
vec3 facing(sampler2D s, ivec2 p) { return normalize(texelFetch(s, p, 0).xyz * 2.0 - 1.0); }
float lift(sampler2D s, ivec2 p) { ivec2 z = textureSize(s, 0) - 1; return texelFetch(s, clamp(p, ivec2(0), z), 0).r; }

// How much sunlight reaches a spot, walking over the heights towards the sun.
float sunlight(sampler2D heights, ivec2 p, float from, float slope, float reach, float soft) {
  vec2 step_ = normalize(vec2(-0.72, -0.69));
  float worst = 0.0, stride = max(1.0 / metre, reach / 220.0);
  for (float d = 0.3; d < reach; d += stride) {
    float y = lift(heights, p + ivec2(round(step_ * d * metre)));
    worst = max(worst, (y - from - d * slope) / (d * soft + 0.25));
  }
  return 1.0 - clamp(worst, 0.0, 1.0);
}
// Darkness of a spot surrounded by higher things.
float corners(sampler2D heights, ivec2 p, float from, float radius) {
  float sum = 0.0;
  for (int i = 0; i < 16; i++) {
    float a = float(i) * 2.39996, r = radius * sqrt((float(i) + 0.5) / 16.0);
    sum += clamp((lift(heights, p + ivec2(vec2(cos(a), sin(a)) * r * metre)) - from) / (r * 1.4 + 0.2), 0.0, 1.0);
  }
  return sum / 16.0;
}
"""

PLAN = COMMON + """
vec3 soilColour(int k) {
  if (k == WOODS) return hex(0x1f4841);
  if (k == SAND || k == GROUND) return hex(0x365c54);
  if (k == GRAVEL) return hex(0x4a7166);
  if (k == ROCK) return hex(0x365850);
  if (k == ROAD || k == PAVED) return hex(0x62877b);
  if (k == RAIL) return hex(0xa9bdae);
  if (k == WATER) return hex(0x2b6276);
  return hex(0x285048);
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec2 f = lot.xy + at * lot.zw;
  vec4 field = texture(fields, f);
  int top = kind(topShape, p), low = kind(cutShape, p);
  float yTop = lift(topHeight, p), yLow = lift(cutHeight, p);
  vec4 stroke = texelFetch(strokes, p, 0);     // wall, small things, window, door
  bool room = field.b > 0.5;
  vec3 sun = normalize(vec3(-0.5, 0.75, -0.48));
  vec3 c;

  if (room) {
    // A plate of enamel with the rooms cut open.
    float deep = field.g - yLow;
    c = hex(0xd3d8c6);
    if (deep > 1.2) c = hex(0xa9b7a6);                               // stairwells and shafts
    else if (low == WATER) c = hex(0x8fb4b6);
    else if (yLow - field.g > 0.28 && low != BUILDING) c = hex(0xc0c8b5);
    c *= 1.0 - 0.30 * corners(cutHeight, p, max(yLow, field.g - 0.3), 0.9);
    c = mix(c, hex(0x8b9c8e), stroke.g * 0.62);
    c = mix(c, hex(0x5fa3b4), stroke.b);
    c = mix(c, hex(0xb98a5a), stroke.a * 0.9);
    c = mix(c, hex(0x16322e), stroke.r);
  } else {
    // Outside, things are seen from above; under a tree you see what stands there.
    bool leaves = top == TREE || top == BUSH;
    bool high = !leaves && top >= BUILDING && yTop > field.r + 9.0;   // cranes and masts
    int k = leaves || high ? low : top;
    float y = leaves || high ? yLow : yTop;
    vec3 g = leaves || high ? facing(cutShape, p) : facing(topShape, p);
    float light = dot(g, sun) / sun.y;
    if (k >= BUILDING && k != TREE && k != BUSH) {
      c = k == CONTAINER ? hex(0x86a496) : k == VEHICLE ? hex(0x7b998c) : k == FENCE ? hex(0x9db3a5) : hex(0x6f9085);
      if (y - field.r < 0.25 && k == BUILDING) c = hex(0x557c71);
      c *= mix(0.74, 1.04, clamp(light, 0.0, 1.0));
    } else {
      if (k == TREE || k == BUSH) k = GRASS;
      c = k == 0 ? hex(0x1a413c) : soilColour(k);
      float relief = clamp(light, 0.45, 1.30);
      c *= mix(1.0, relief, k == ROCK ? 0.55 : k == WATER ? 0.0 : 0.42);
      if (k == WATER) c *= 0.94 + 0.12 * smoothstep(2.5, 0.0, y - field.r + 1.0);
      if (interval > 0.0 && k != WATER && k != 0) {
        float h = field.r / interval, w = max(fwidth(h), 1e-4);
        float line = 1.0 - smoothstep(0.35, 1.25, abs(fract(h - 0.5) - 0.5) / w);
        c = mix(c, hex(0x7fa497), line * 0.20 * clamp(1.4 - w * 1.8, 0.0, 1.0));
      }
    }
    // Edges of the small things, so that a car reads as a car.
    float jump = 0.0;
    for (int i = 0; i < 4; i++) {
      ivec2 o = i == 0 ? ivec2(1, 0) : i == 1 ? ivec2(-1, 0) : i == 2 ? ivec2(0, 1) : ivec2(0, -1);
      jump = max(jump, y - (leaves || high ? lift(cutHeight, p + o) : lift(topHeight, p + o)));
    }
    if (k >= BUILDING && k < TREE) c = mix(c, hex(0x1d443e), smoothstep(0.35, 0.8, jump) * 0.75);
    c *= mix(0.62, 1.0, sunlight(solid, p, y, 1.0, 12.0, 0.10));
    c *= 1.0 - 0.28 * corners(solid, p, y, 1.6);
    c *= mix(0.84, 1.0, sunlight(topHeight, p, y, 1.0, 3.2, 0.35));   // trees only shade their own foot
    if (high) c = mix(c, hex(0x9db3a5), 0.62);
    else if (stroke.r > 0.0 && k >= BUILDING) c = mix(c, hex(0xb9c7b8), stroke.r * 0.85);
    if (leaves) {
      float tall = clamp((yTop - field.r) / 14.0, 0.0, 1.0);
      float shine = clamp(0.25 + 0.85 * dot(facing(topShape, p), sun), 0.0, 1.0);
      vec3 leaf = mix(hex(0x193f39), hex(0x35705f), tall * shine);
      leaf *= 1.0 - 0.35 * corners(topHeight, p, yTop, 1.1);
      c = mix(c, leaf, top == TREE ? 0.80 : 0.45);
    }
  }
  // Beyond the border the drawing sinks back into the wall.
  c = mix(hex(0x1a413c), c, field.a);
  ink = vec4(c, 1.0);
}
"""

PHOTO = COMMON + """
uniform sampler2D cutColour;
uniform int below;           // 1 when the open floor is under the ground
// The surfaces of the game, evened out a little so that nothing is black or glares.
vec3 surface(int k, vec3 c) {
  float grey = dot(c, vec3(0.3, 0.59, 0.11));
  if (k == TREE) c = mix(vec3(grey), vec3(0.36, 0.47, 0.27), 0.75) * (0.55 + grey * 0.6);
  else if (k == BUSH) c = mix(c, vec3(0.38, 0.46, 0.28), 0.55);
  else if (k == WATER) c = vec3(0.19, 0.31, 0.33);
  else if (k == ROCK) c = pow(c, vec3(0.9)) * 0.80 / (0.42 + grey);  // some rocks are almost white
  else if (k <= GRAVEL) c = pow(c, vec3(0.80)) * 1.12;
  else c = pow(c, vec3(0.86)) * 1.08;
  return k == 0 || dot(c, vec3(1.0)) < 0.03 ? vec3(0.10, 0.25, 0.23) : c;
}
vec3 calm(vec3 c) { return min(c, 0.6) + 0.27 * (1.0 - exp(-max(c - 0.6, 0.0) / 0.27)); }  // white roofs must not glare
// Seen from the sky, in sunlight.
vec3 outdoors(ivec2 p) {
  float y = lift(topHeight, p);
  vec3 c = surface(kind(topShape, p), texelFetch(topColour, p, 0).rgb);
  float light = max(dot(facing(topShape, p), normalize(vec3(-0.5, 0.72, -0.48))), 0.0);
  float sun = sunlight(topHeight, p, y, 0.9, 26.0, 0.07);
  float open = 1.0 - 0.55 * corners(topHeight, p, y, 2.2);
  return calm(c * (vec3(0.50, 0.56, 0.60) * open + vec3(0.92, 0.86, 0.74) * light * sun));
}
"""

AERIAL = PHOTO + """
void main() {
  vec4 field = texture(fields, lot.xy + at * lot.zw);
  ink = vec4(clamp(mix(hex(0x1a413c), outdoors(ivec2(gl_FragCoord.xy)), field.a), 0.0, 1.0), 1.0);
}
"""

# The same photo with the buildings cut open at one floor: the rooms are lit, their walls are solid.
INSIDE = PHOTO + """
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec4 field = texture(fields, lot.xy + at * lot.zw);
  vec3 c;
  if (field.b > 0.5) {
    float y = lift(cutHeight, p), deep = field.g - y;
    c = surface(kind(cutShape, p), texelFetch(cutColour, p, 0).rgb);
    float grey = dot(c, vec3(0.3, 0.59, 0.11));
    c *= pow(max(grey, 0.02), 0.52) * 1.02 / max(grey, 0.02);          // lamps: dark floors come up
    float light = dot(facing(cutShape, p), normalize(vec3(-0.35, 0.85, -0.33)));
    c *= 0.62 + 0.42 * clamp(light, 0.0, 1.0);
    c *= mix(0.66, 1.0, sunlight(cutHeight, p, y, 1.1, 4.0, 0.30));
    c *= 1.0 - 0.60 * corners(cutHeight, p, max(y, field.g - 0.3), 1.0);
    c *= 1.0 - 0.45 * smoothstep(1.0, 3.2, deep);                      // stairwells and shafts
    c = calm(c);
    vec4 stroke = texelFetch(strokes, p, 0);     // wall, small things, window, door
    c = mix(c, hex(0x9fb9bd), stroke.b * 0.8);
    c = mix(c, hex(0x101d1c), stroke.r);
  } else c = outdoors(p) * (below == 1 ? 0.42 : 1.0);
  ink = vec4(clamp(mix(hex(0x1a413c), c, field.a), 0.0, 1.0), 1.0);
}
"""


# Small tools that work on whole layers: widen or shrink shapes, sort strokes, drop the trees.
SWEEP = """
#version 430
out vec4 ink; uniform sampler2D source; uniform ivec2 along; uniform ivec4 size; uniform int widest;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), last = textureSize(source, 0) - 1;
  vec4 best = texelFetch(source, p, 0);
  int reach = max(max(size.x, size.y), max(size.z, size.w));
  for (int d = -(reach / 2); d <= (reach - 1) / 2; d++) {
    vec4 v = texelFetch(source, clamp(p + along * d, ivec2(0), last), 0);
    bvec4 near = bvec4(d >= -(size.x / 2) && d <= (size.x - 1) / 2, d >= -(size.y / 2) && d <= (size.y - 1) / 2,
                       d >= -(size.z / 2) && d <= (size.z - 1) / 2, d >= -(size.w / 2) && d <= (size.w - 1) / 2);
    best = mix(best, widest == 1 ? max(best, v) : min(best, v), near);
  }
  ink = best;
}
"""
SORT = """
#version 430
out vec4 ink; uniform sampler2D walls; uniform sampler2D panes;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  int w = int(texelFetch(walls, p, 0).r * 255.0 + 0.5), g = int(texelFetch(panes, p, 0).r * 255.0 + 0.5);
  ink = vec4(w == 21, w == 32, g == 22, g == 23);
}
"""
BARE = """
#version 430
out vec4 ink; uniform sampler2D topShape; uniform sampler2D topHeight; uniform sampler2D cutHeight; uniform sampler2D opened; uniform int last;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  float low = texelFetch(cutHeight, p, 0).r;
  if (last == 1) { ink = vec4(max(texelFetch(opened, p, 0).r, low)); return; }
  ink = vec4(texelFetch(topShape, p, 0).a * 255.0 > 39.5 ? low : texelFetch(topHeight, p, 0).r);
}
"""


class Ink:
    def __init__(self, camera: Camera):
        self.gl = camera.gl
        codes = {"plan": PLAN, "aerial": AERIAL, "inside": INSIDE, "sweep": SWEEP, "sort": SORT, "bare": BARE}
        self.looks = {name: self.gl.program(vertex_shader=VERTEX, fragment_shader=code) for name, code in codes.items()}
        self.sheets = {name: self.gl.vertex_array(program, []) for name, program in self.looks.items()}

    def _run(self, name: str, area: tuple, parts: int, dtype: str, sources: dict, **values):
        """One pass over a whole layer; returns the new layer."""
        program = self.looks[name]
        for i, (key, sheet) in enumerate(sources.items()):
            if key in program:
                sheet.use(i)
                program[key].value = i
        for key, value in values.items():
            if key in program:
                program[key].value = value
        target = self.gl.texture(area, parts, dtype=dtype)
        frame = self.gl.framebuffer([target])
        frame.use()
        self.gl.disable(moderngl.DEPTH_TEST)
        self.sheets[name].render(moderngl.TRIANGLES, 3)
        self.gl.enable(moderngl.DEPTH_TEST)
        frame.release()
        return target

    def sweep(self, layer, sizes: tuple, widest: bool, dtype: str):
        """Widens (or shrinks) each channel by its own number of pixels. Uses the layer up."""
        for along in ((1, 0), (0, 1)):
            after = self._run("sweep", layer.size, layer.components, dtype, {"source": layer}, along=along, size=sizes, widest=int(widest))
            layer.release()
            layer = after
        return layer

    def strokes(self, walls, panes, metre: float):
        """Thickens the cut lines: hollow walls become solid, everything else stays a thin line.
        Channels: walls, small things, windows, doors."""
        gap, thin = max(3, int(metre * 0.42) | 1), max(1, round(metre * 0.07))
        layer = self._run("sort", walls.size, 4, "f1", {"walls": walls, "panes": panes})
        layer = self.sweep(layer, (gap, thin, thin * 2, thin * 2), True, "f1")
        layer = self.sweep(layer, (gap, 1, 1, 1), False, "f1")
        return self.sweep(layer, (max(1, round(metre * 0.14)), 1, 1, 1), True, "f1")

    def solid(self, top: dict, cut: dict, metre: float):
        """Heights without trees, cables and poles: only what throws a shadow worth drawing."""
        size = (max(3, int(metre * 0.9) | 1),) * 4
        sheets = {"topShape": top["shape"], "topHeight": top["height"], "cutHeight": cut["height"]}
        layer = self._run("bare", top["height"].size, 1, "f4", sheets, last=0)
        layer = self.sweep(self.sweep(layer, size, False, "f4"), size, True, "f4")
        done = self._run("bare", top["height"].size, 1, "f4", {**sheets, "opened": layer}, last=1)
        layer.release()
        return done

    def texture(self, data: np.ndarray, smooth: bool = False):
        data = np.ascontiguousarray(data)
        parts = 1 if data.ndim == 2 else data.shape[2]
        t = self.gl.texture((data.shape[1], data.shape[0]), parts, data.tobytes(), dtype="f4" if data.dtype == np.float32 else "f1", alignment=1)
        kind = moderngl.LINEAR if smooth else moderngl.NEAREST
        t.filter = (kind, kind)
        t.repeat_x = t.repeat_y = False
        return t

    def draw(self, look: str, layers: dict, fields, lot: tuple, metre: float, interval: float, below: bool = False) -> np.ndarray:
        """Uses the layers up. Returns the tile at half their size, which smooths every edge."""
        w, h = layers["topHeight"].size
        for sheet in layers.values():
            sheet.repeat_x = sheet.repeat_y = False
        target = self._run(look, (w, h), 4, "f1", {"fields": fields, **layers}, lot=lot, metre=metre, interval=interval, below=int(below))
        target.build_mipmaps(max_level=1)
        out = np.frombuffer(target.read(level=1, alignment=1), np.uint8).reshape(h // 2, w // 2, 4)[:, :, :3].copy()
        for sheet in (*layers.values(), target):
            sheet.release()
        return out
