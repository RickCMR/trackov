"""Looks straight down on a map with the graphics card and writes down what it sees.

For every pixel: the colour of the surface, which way it faces, how high it is and what kind
of thing it is. `ink.py` turns those layers into a drawing.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin

import moderngl
import numpy as np

from .kinds import GROUND

ART = 128  # pixels per side of the small textures

VERTEX = """
#version 430
in vec3 p; in vec3 n; in vec2 t;
in vec4 r0; in vec4 r1; in vec4 r2; in vec4 st; in vec4 tag;
uniform vec4 turn;      // plan x and y from world x and z
uniform vec4 view;      // centre and half size of the tile, in plan metres
uniform vec2 span;      // lowest and highest world height
out vec3 at; out vec3 facing; out vec2 uv; flat out vec4 kind;
void main() {
  vec4 q = vec4(p, 1.0);
  vec3 w = vec3(dot(r0, q), dot(r1, q), dot(r2, q));
  facing = vec3(dot(r0.xyz, n), dot(r1.xyz, n), dot(r2.xyz, n));
  vec2 plan = vec2(dot(turn.xy, w.xz), dot(turn.zw, w.xz));
  at = vec3(plan.x, w.y, plan.y);
  uv = t * st.xy + st.zw; kind = tag;
  gl_Position = vec4((plan - view.xy) / view.zw, 1.0 - 2.0 * (w.y - span.x) / (span.y - span.x), 1.0);
}
"""

FRAGMENT = """
#version 430
in vec3 at; in vec3 facing; in vec2 uv; flat in vec4 kind;
uniform vec4 turn;
uniform sampler2DArray art;
uniform sampler2D floorline;   // height of the cut above each spot
uniform vec4 field;            // plan rectangle the cut covers
uniform int cut; uniform int upward; uniform int only;
layout(location = 0) out vec4 colour;
layout(location = 1) out vec4 shape;
layout(location = 2) out float height;
uniform sampler2D tints;
void main() {
  if (cut == 1) {
    vec2 f = (at.xz - field.xy) / field.zw;
    if (at.y > texture(floorline, f).r) discard;
  }
  float sort = mod(kind.y, 256.0);
  if (only == 1 && sort != 20.0 && sort != 22.0 && sort != 10.0) discard;   // what a roof can be made of
  if (only == 2 && sort != 12.0) discard;                                   // water
  if (only == 3 && (sort == 13.0 || sort == 6.0)) discard;                  // all but the painted roads
  // Faces that look up: mirrored pieces wind the other way.
  if (upward == 1 && gl_FrontFacing == (kind.y > 255.5)) discard;
  vec4 c = kind.x < 0.0 ? vec4(1.0) : texture(art, vec3(uv, kind.x));
  if (kind.z > 0.0 && c.a < kind.z) discard;
  c.rgb *= texelFetch(tints, ivec2(int(kind.w) % 1024, int(kind.w) / 1024), 0).rgb;
  vec3 g = normalize(cross(dFdx(at), dFdy(at)));
  if (g.y < 0.0) g = -g;
  colour = vec4(c.rgb, 1.0);
  shape = vec4(g * 0.5 + 0.5, sort / 255.0);
  height = at.y;
}
"""

# Every triangle that crosses the cut becomes one stroke: a wall, seen from above.
SLICE_VERTEX = VERTEX.replace("out vec3 at; out vec3 facing; out vec2 uv; flat out vec4 kind;", "out vec3 vat; flat out vec4 vkind; vec3 at, facing; vec2 uv; vec4 kind;") \
    .replace("uv = t * st.xy + st.zw; kind = tag;", "uv = t * st.xy + st.zw; vat = at; vkind = tag;")
SLICE_GEOMETRY = """
#version 430
layout(triangles) in; layout(line_strip, max_vertices = 2) out;
in vec3 vat[]; flat in vec4 vkind[];
uniform vec4 view; uniform sampler2D floorline; uniform vec4 field;
flat out float what;
void main() {
  if (vkind[0].y == 0.0) return;
  vec2 mid = (vat[0].xz + vat[1].xz + vat[2].xz) / 3.0;
  float level = texture(floorline, (mid - field.xy) / field.zw).r;
  vec3 up = cross(vat[1] - vat[0], vat[2] - vat[0]);
  if (abs(up.y) > 0.75 * length(up)) return;   // floors and slopes are not walls
  int found = 0;
  for (int i = 0; i < 3 && found < 2; i++) {
    vec3 a = vat[i], b = vat[(i + 1) % 3];
    if ((a.y > level) == (b.y > level)) continue;
    vec3 x = mix(a, b, (level - a.y) / (b.y - a.y));
    what = mod(vkind[0].y, 256.0);
    gl_Position = vec4((x.xz - view.xy) / view.zw, 0.0, 1.0);
    EmitVertex(); found++;
  }
  EndPrimitive();
}
"""
SLICE_FRAGMENT = """
#version 430
flat in float what; layout(location = 0) out float mark;
void main() { mark = what / 255.0; }
"""

GROUND_VERTEX = """
#version 430
in vec2 g; in float y;
uniform vec4 turn; uniform vec4 view; uniform vec2 span; uniform vec4 lot;  // terrain origin and size
out vec3 at; out vec2 uv;
void main() {
  vec2 w = lot.xy + g * lot.zw;
  at = vec3(dot(turn.xy, w), y, dot(turn.zw, w)); uv = g;
  gl_Position = vec4((at.xz - view.xy) / view.zw, 1.0 - 2.0 * (y - span.x) / (span.y - span.x), 1.0);
}
"""
GROUND_FRAGMENT = """
#version 430
in vec3 at; in vec2 uv;
uniform sampler2DArray weights; uniform sampler2DArray art; uniform sampler2D holes; uniform sampler2D floorline; uniform vec4 field; uniform int cut;
uniform int count; uniform float layer[32]; uniform float repeat[32]; uniform float sort[32];
layout(location = 0) out vec4 colour; layout(location = 1) out vec4 shape; layout(location = 2) out float height;
void main() {
  if (texture(holes, uv).r < 0.5) discard;
  if (cut == 1 && at.y > texture(floorline, (at.xz - field.xy) / field.zw).r) discard;
  vec3 sum = vec3(0.0); float all = 0.0, best = 0.0; int top = 0;
  for (int i = 0; i < count; i++) {
    float w = texture(weights, vec3(uv, float(i / 4)))[i % 4];
    if (w <= 0.004) continue;
    vec3 near = layer[i] < 0.0 ? vec3(0.4) : texture(art, vec3(uv * repeat[i], layer[i])).rgb;
    vec3 far = layer[i] < 0.0 ? vec3(0.4) : textureLod(art, vec3(uv, layer[i]), 7.0).rgb;
    sum += w * mix(far, near, 0.45); all += w;
    if (w > best) { best = w; top = i; }
  }
  vec3 g = normalize(cross(dFdx(at), dFdy(at)));
  if (g.y < 0.0) g = -g;
  colour = vec4(sum / max(all, 0.01), 1.0);
  shape = vec4(g * 0.5 + 0.5, sort[top] / 255.0);
  height = at.y;
}
"""


@dataclass
class Look:
    """What one surface looks like: its small texture, tint, cut-out level and kind."""
    art: tuple | None
    tint: tuple
    cutoff: float
    kind: int
    spread: tuple = (1.0, 1.0, 0.0, 0.0)


def card() -> str | None:
    """What is wrong with the graphics card, if it cannot draw."""
    try:
        moderngl.create_standalone_context(require=430).release()
    except Exception as error:  # moderngl has no kind of its own for this
        return str(error)
    return None


class Camera:
    def __init__(self, rotation: float):
        angle = radians(rotation)
        # The same turn as terrain.project, so the drawing lines up with every mark.
        self.turn = (cos(angle), sin(angle), sin(angle), -cos(angle))
        self.gl = moderngl.create_standalone_context(require=430)
        for _ in range(8):  # what the driver may have to say about opening it is not about the drawing
            if self.gl.error == "GL_NO_ERROR":
                break
        self.gl.enable(moderngl.DEPTH_TEST)
        self.paint = self.gl.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.slice = self.gl.program(vertex_shader=SLICE_VERTEX, geometry_shader=SLICE_GEOMETRY, fragment_shader=SLICE_FRAGMENT)
        self.soil = self.gl.program(vertex_shader=GROUND_VERTEX, fragment_shader=GROUND_FRAGMENT)
        self.sets: dict[str, tuple] = {}
        self.lots: list[tuple] = []

    def check(self, *serious: str) -> None:
        """The card says nothing by itself when it cannot take more, and the drawing would come out empty."""
        error = self.gl.error
        if error != "GL_NO_ERROR" and (not serious or error in serious):
            raise MemoryError(f"the graphics card could not hold it ({error})")

    # Loading -------------------------------------------------------------

    def load_art(self, pictures: dict) -> None:
        from PIL import Image

        self.slot, layers = {}, []
        limit = self.gl.info["GL_MAX_ARRAY_TEXTURE_LAYERS"]
        for key, image in pictures.items():
            if image is None or len(layers) >= limit:
                continue
            if image.shape[:2] != (ART, ART):
                image = np.asarray(Image.fromarray(np.ascontiguousarray(image)).resize((ART, ART), Image.BOX))
            self.slot[key] = len(layers)
            layers.append(image)
        self.art = self.gl.texture_array((ART, ART, max(1, len(layers))), 4, np.stack(layers).tobytes() if layers else None)
        self.art.build_mipmaps()
        self.art.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.art.anisotropy = 4.0

    def load(self, name: str, shapes: dict, rows: list) -> None:
        """rows: (mesh key, submesh, matrix, Look)."""
        tints: dict = {}
        groups: dict = {}
        for mesh, part, matrix, look in rows:
            groups.setdefault((mesh, part), []).append((matrix, look))
        first_vertex, first_index, offsets = 0, 0, {}
        points, normals, uvs, faces, commands, placed = [], [], [], [], [], []
        base = 0
        for (mesh, part), members in groups.items():
            shape = shapes[mesh]
            if mesh not in offsets:
                offsets[mesh] = first_vertex
                points.append(shape.points); normals.append(shape.normals); uvs.append(shape.uv)
                first_vertex += len(shape.points)
            index = shape.faces[part]
            faces.append(index.ravel())
            commands.append((index.size, len(members), first_index, offsets[mesh], base))
            first_index += index.size
            base += len(members)
            for matrix, look in members:
                tint = tints.setdefault(look.tint, len(tints))
                placed.append((*matrix[0], *matrix[1], *matrix[2], *look.spread, self.slot.get(look.art, -1), look.kind + 256 * (np.linalg.det(matrix[:3, :3]) < 0), look.cutoff, tint))
        if not commands:
            return
        mesh_data = np.concatenate([np.concatenate(points), np.concatenate(normals), np.concatenate(uvs)], axis=1).astype("f4")
        vertices = self.gl.buffer(mesh_data.tobytes())
        indices = self.gl.buffer(np.concatenate(faces).astype("u4").tobytes())
        instances = self.gl.buffer(np.array(placed, "f4").tobytes())
        table = np.zeros((1024 * (len(tints) // 1024 + 1), 4), "f4")
        table[: len(tints), :3] = [t[:3] for t in tints]
        palette = self.gl.texture((1024, len(table) // 1024), 4, table.tobytes(), dtype="f4")
        layout = [(vertices, "3f 3f 2f", "p", "n", "t"), (instances, "4f 4f 4f 4f 4f/i", "r0", "r1", "r2", "st", "tag")]
        self.sets[name] = (
            self.gl.vertex_array(self.paint, layout, indices, skip_errors=True),
            self.gl.vertex_array(self.slice, layout, indices, skip_errors=True),
            self.gl.buffer(np.array(commands, "u4").tobytes()), len(commands), palette,
        )

    def load_ground(self, ground, looks: list[tuple]) -> None:
        """looks: (art key, repeats over the terrain, kind) for each layer."""
        side = len(ground.heights)
        line = np.linspace(0, 1, side, dtype="f4")
        gx, gz = np.meshgrid(line, line)
        data = np.stack([gx.ravel(), gz.ravel(), (ground.heights + ground.origin[1]).ravel()], axis=1).astype("f4")
        a = (np.arange(side - 1)[:, None] * side + np.arange(side - 1)).ravel()
        faces = np.stack([a, a + side, a + 1, a + 1, a + side, a + side + 1], axis=1).astype("u4")
        w = ground.weights
        sheets = w.shape[2] // 4
        weights = self.gl.texture_array((w.shape[1], w.shape[0], sheets), 4, np.ascontiguousarray(w.reshape(w.shape[0], w.shape[1], sheets, 4).transpose(2, 0, 1, 3)).tobytes())
        weights.repeat_x = weights.repeat_y = False
        hole = ground.holes if ground.holes is not None else np.ones((1, 1), np.uint8)
        holes = self.gl.texture(hole.shape[::-1], 1, (np.ascontiguousarray(hole > 0).astype("u1") * 255).tobytes(), alignment=1)
        holes.filter = (moderngl.NEAREST, moderngl.NEAREST)
        vao = self.gl.vertex_array(self.soil, [(self.gl.buffer(data.tobytes()), "2f 1f", "g", "y")], self.gl.buffer(faces.tobytes()))
        self.lots.append((vao, weights, holes, (ground.origin[0], ground.origin[2], ground.size[0], ground.size[2]), looks[:32]))

    # Looking -------------------------------------------------------------

    def shoot(self, box: tuple, scale: float, span: tuple, sets: list[str], floorline: np.ndarray | None = None, field: tuple | None = None,
              soil: bool = True, upward: bool = False, lowest: bool = False, only: int = 0, keep: bool = False) -> dict:
        """box: x, y, width, height in plan metres; scale: pixels per metre. `floorline` hides what is
        above it, `upward` keeps faces you could stand on, `lowest` keeps the deepest one, `only`
        picks some kinds, `keep` leaves the layers on the card instead of bringing them back."""
        w, h = round(box[2] * scale), round(box[3] * scale)
        colour, shape, height = self.gl.texture((w, h), 4), self.gl.texture((w, h), 4), self.gl.texture((w, h), 1, dtype="f4")
        depth = self.gl.depth_renderbuffer((w, h))
        frame = self.gl.framebuffer([colour, shape, height], depth)
        frame.use()
        frame.clear(0, 0, 0, 0, depth=0.0 if lowest else 1.0)
        self.gl.depth_func = ">" if lowest else "<"
        view = (box[0] + box[2] / 2, box[1] + box[3] / 2, box[2] / 2, box[3] / 2)
        line = self._floorline(floorline)
        for program in (self.paint, self.soil):
            program["turn"].value, program["view"].value, program["span"].value = self.turn, view, span
        self.art.use(0); line.use(1)
        self.paint["art"].value, self.paint["tints"].value = 0, 2
        for program in (self.paint, self.soil):
            program["cut"].value, program["field"].value, program["floorline"].value = int(floorline is not None), field or (0, 0, 1, 1), 1
        self.paint["upward"].value, self.paint["only"].value = int(upward), only
        for name in sets:
            if name in self.sets:
                vao, _, commands, count, palette = self.sets[name]
                palette.use(2)
                vao.render_indirect(commands, moderngl.TRIANGLES, count)
        if soil:
            for vao, weights, holes, lot, looks in self.lots:
                weights.use(3); holes.use(4)
                self.soil["art"].value, self.soil["weights"].value, self.soil["holes"].value = 0, 3, 4
                self.soil["lot"].value, self.soil["count"].value = lot, len(looks)
                pad = lambda values, blank: list(values) + [blank] * (32 - len(looks))
                self.soil["layer"].value = pad([self.slot.get(l[0], -1) for l in looks], -1)
                self.soil["repeat"].value = pad([l[1] for l in looks], 1)
                self.soil["sort"].value = pad([l[2] for l in looks], GROUND)
                vao.render(moderngl.TRIANGLES)
        self.gl.depth_func = "<"
        for thing in (frame, depth, line):
            if not (thing is frame and not keep):
                thing.release()
        if keep:
            return {"colour": colour, "shape": shape, "height": height}
        read = lambda n, parts, kind: np.frombuffer(frame.read(components=parts, attachment=n, dtype=kind, alignment=1), kind.replace("f1", "u1")).reshape(h, w, parts)
        out = {"colour": read(0, 4, "f1").copy(), "shape": read(1, 4, "f1").copy(), "height": read(2, 1, "f4")[:, :, 0].copy()}
        for thing in (frame, colour, shape, height):
            thing.release()
        return out

    def cut(self, box: tuple, scale: float, sets: list[str], floorline: np.ndarray, field: tuple):
        """Where solid things cross the cut, as thin strokes holding their kind. Stays on the card."""
        w, h = round(box[2] * scale), round(box[3] * scale)
        mark = self.gl.texture((w, h), 1)
        frame = self.gl.framebuffer([mark])
        frame.use(); frame.clear()
        self.gl.disable(moderngl.DEPTH_TEST)
        line = self._floorline(floorline)
        line.use(1)
        p = self.slice
        p["turn"].value, p["field"].value, p["floorline"].value = self.turn, field, 1
        p["view"].value = (box[0] + box[2] / 2, box[1] + box[3] / 2, box[2] / 2, box[3] / 2)
        for name in sets:
            if name in self.sets:
                _, vao, commands, count, _ = self.sets[name]
                vao.render_indirect(commands, moderngl.TRIANGLES, count)
        self.gl.enable(moderngl.DEPTH_TEST)
        frame.release(); line.release()
        return mark

    def close(self) -> None:
        self.gl.release()

    def _floorline(self, grid: np.ndarray | None):
        grid = np.zeros((1, 1), "f4") if grid is None else np.ascontiguousarray(grid).astype("f4")
        texture = self.gl.texture(grid.shape[::-1], 1, grid.tobytes(), dtype="f4")
        texture.repeat_x = texture.repeat_y = False
        return texture
