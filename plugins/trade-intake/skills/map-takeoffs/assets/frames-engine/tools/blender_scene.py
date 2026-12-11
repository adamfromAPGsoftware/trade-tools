"""Build the design in 3D with Blender and render it.

Run by `frames.py render` and `frames.py products --images`, never by hand:
    blender -b --factory-startup -P tools/blender_scene.py -- scene.json
or, where Blender's Python module is installed:
    python tools/blender_scene.py -- scene.json

scene.json (written by frames.py):
    mode: "house" (the design on the building) or "products" (one picture per product)
    colour: [r, g, b] of the frame powder coat, 0-1
    frames: [{tag, type, w, h, x, z, side, lights, opening, transom, top_share, obscure, door}]  (metres)
    house: {width, depth, levels: [{name, z0, z1}], roof_z}   (house mode)
    out: folder to write to; size: [w, h]; samples: int
Everything is simple boxes: a demo of the idea, not a photoreal model.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

FACE = 0.05      # frame face width, m
DEPTH = 0.10     # frame depth
SASH = 0.04      # sash face width
MULL = 0.04      # mullion and transom width


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return json.loads(Path(a[0]).read_text())


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, rgb, rough=0.5, metal=0.0, alpha=1.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
        b.inputs["IOR"].default_value = 1.5
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def box(name, x0, x1, y0, y1, z0, z1, material, parent=None):
    """An axis-aligned box between two corners (metres)."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.active_object
    o.name = name
    o.scale = (max(abs(x1 - x0), 1e-4), max(abs(y1 - y0), 1e-4), max(abs(z1 - z0), 1e-4))
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(material)
    if parent:
        o.parent = parent
    return o


def frame(f, M):
    """One window or door, built in a local frame: x across, z up, y = depth (outside is -y).
    Returns an empty that holds every part, so it can be placed and turned onto any wall."""
    bpy.ops.object.empty_add(location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = f["tag"]
    w, h = f["w"], f["h"]
    al, glass = M["al"], M["obscure"] if f.get("obscure") else M["glass"]
    # outer frame
    box("head", 0, w, 0, DEPTH, h - FACE, h, al, root)
    box("sill", 0, w, 0, DEPTH, 0, FACE, al, root)
    box("jamb L", 0, FACE, 0, DEPTH, 0, h, al, root)
    box("jamb R", w - FACE, w, 0, DEPTH, 0, h, al, root)
    n, opening = f["lights"], f["opening"]
    top0 = FACE
    if f.get("transom"):                       # a fixed light under the opening lights
        top0 = h - (h - 2 * FACE) * f["top_share"] - FACE
        box("transom", FACE, w - FACE, 0, DEPTH, top0 - MULL / 2, top0 + MULL / 2, al, root)
        box("glass low", FACE, w - FACE, DEPTH / 2 - 0.003, DEPTH / 2 + 0.003, FACE, top0 - MULL / 2, glass, root)
        top0 += MULL / 2
    inner_w = w - 2 * FACE
    lw = inner_w / n
    sliding = f["type"].startswith("sliding") or f["type"] == "stacker_door"
    opens = _opening_lights(f["type"], n, opening)
    for k in range(n):
        x0, x1 = FACE + k * lw, FACE + (k + 1) * lw
        z0, z1 = top0, h - FACE
        if k and not sliding:
            box(f"mullion {k}", x0 - MULL / 2, x0 + MULL / 2, 0, DEPTH, z0, z1, al, root)
        if sliding:                              # panels overlap and sit on two tracks
            y = 0.02 if k % 2 == 0 else 0.055
            a0, a1 = x0 - (0.03 if k else 0), x1 + (0.03 if k < n - 1 else 0)
            _sash(root, a0, a1, z0, z1, y, al, glass)
        elif k in opens:                          # an opening sash: its own frame, a little proud
            _sash(root, x0 + 0.005, x1 - 0.005, z0 + 0.005, z1 - 0.005, -0.012, al, glass)
            hx = x1 - SASH * 1.6 if k % 2 == 0 else x0 + SASH * 1.6   # handle on the closing side
            box("handle", hx - 0.012, hx + 0.012, -0.05, -0.012, (z0 + z1) / 2 - 0.07, (z0 + z1) / 2 + 0.07, M["handle"], root)
        else:
            box(f"glass {k}", x0, x1, DEPTH / 2 - 0.003, DEPTH / 2 + 0.003, z0, z1, glass, root)
    return root


def _sash(root, x0, x1, z0, z1, y, al, glass):
    d = 0.045
    box("sash top", x0, x1, y, y + d, z1 - SASH, z1, al, root)
    box("sash bottom", x0, x1, y, y + d, z0, z0 + SASH, al, root)
    box("sash L", x0, x0 + SASH, y, y + d, z0, z1, al, root)
    box("sash R", x1 - SASH, x1, y, y + d, z0, z1, al, root)
    box("sash glass", x0 + SASH, x1 - SASH, y + d / 2 - 0.003, y + d / 2 + 0.003, z0 + SASH, z1 - SASH, glass, root)


def _opening_lights(typ, n, opening):
    if opening <= 0:
        return []
    if opening >= n:
        return list(range(n))
    if n == 3 and opening == 2:
        return [0, 2]
    return [0] if typ.startswith("sliding") else [n - 1]


def materials(S):
    c = S["colour"]
    return {
        "al": mat("powder coat", c, rough=0.35, metal=0.6),
        "glass": mat("glass", (0.55, 0.74, 0.78), rough=0.04, transmission=0.92),
        "obscure": mat("obscure glass", (0.92, 0.95, 0.96), rough=0.45, transmission=0.9),
        "handle": mat("handle", (0.75, 0.75, 0.75), rough=0.25, metal=1.0),
        "render": mat("rendered wall", (0.78, 0.76, 0.72), rough=0.9),
        "clad": mat("cladding", (0.30, 0.33, 0.32), rough=0.7),
        "roof": mat("roof", (0.22, 0.23, 0.24), rough=0.5, metal=0.4),
        "ground": mat("lawn", (0.12, 0.22, 0.08), rough=1.0),
        "path": mat("concrete", (0.62, 0.61, 0.58), rough=0.95),
        "inside": mat("inside", (0.16, 0.15, 0.14), rough=1.0),
        "board": mat("board shadow", (0.2, 0.22, 0.21), rough=0.8),
    }


def world(strength=1.0, rgb=(0.42, 0.62, 0.92)):
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*rgb, 1)
    bg.inputs["Strength"].default_value = strength


def sun(rot=(math.radians(50), 0, math.radians(-35)), energy=2.6):
    bpy.ops.object.light_add(type="SUN", rotation=rot)
    bpy.context.active_object.data.energy = energy


def camera(loc, target, lens=35):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    bpy.context.scene.camera = cam
    return cam


def render_to(path, S, transparent=False, gpu=False):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU" if gpu else "CPU"
    sc.cycles.samples = S.get("samples", 48)
    try:
        sc.cycles.use_denoising = True
    except AttributeError:
        pass
    sc.render.resolution_x, sc.render.resolution_y = S.get("size", [1600, 1000])
    sc.render.film_transparent = transparent
    try:
        sc.view_settings.view_transform = "AgX"
        for look in ("AgX - Medium High Contrast", "AgX - Punchy"):
            try:
                sc.view_settings.look = look
                break
            except TypeError:
                continue
    except TypeError:
        sc.view_settings.view_transform = "Filmic"
    sc.view_settings.exposure = S.get("exposure", 0.0)
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------ the house
def place(o, f, H):
    """Turn and move a frame onto its wall. Each wall is seen from outside, drawing left = camera left."""
    W, D = H["width"], H["depth"]
    side, x, z = f["side"], f["x"], f["z"]
    if side == "front":       # y = 0, outside is -y
        o.location = (x, -0.06, z)
    elif side == "back":      # y = D, outside is +y, so the drawing runs the other way
        o.location = (W - x, D + 0.06, z); o.rotation_euler[2] = math.pi
    elif side == "right":     # x = W, outside is +x
        o.location = (W + 0.06, x, z); o.rotation_euler[2] = math.pi / 2
    else:                     # left: x = 0, outside is -x
        o.location = (-0.06, D - x, z); o.rotation_euler[2] = -math.pi / 2


def house(S):
    reset()
    M = materials(S)
    H = S["house"]
    W, D = H["width"], H["depth"]
    T = 0.25
    for lv in H["levels"]:                                   # walls, one storey at a time
        m = M["clad"] if lv["z0"] > 1 else M["render"]
        walls = [box(f"{lv['name']} front", 0, W, -T / 2, T / 2, lv["z0"], lv["z1"], m),
                 box(f"{lv['name']} back", 0, W, D - T / 2, D + T / 2, lv["z0"], lv["z1"], m),
                 box(f"{lv['name']} left", -T / 2, T / 2, 0, D, lv["z0"], lv["z1"], m),
                 box(f"{lv['name']} right", W - T / 2, W + T / 2, 0, D, lv["z0"], lv["z1"], m)]
        for f in S["frames"]:                                # cut each opening out of its wall
            if not (lv["z0"] - 0.01 <= f["z"] < lv["z1"]):
                continue
            wall = walls[["front", "back", "left", "right"].index(f["side"])]
            cut = _cutter(f, H, T)
            bm = wall.modifiers.new("opening " + f["tag"], "BOOLEAN")
            bm.operation, bm.object, bm.solver = "DIFFERENCE", cut, "EXACT"
            cut.hide_render = True; cut.hide_viewport = True
        box(f"{lv['name']} floor", 0, W, 0, D, lv["z0"] - 0.2, lv["z0"], M["inside"])
        if lv["z0"] > 1:                                     # board lines on the cladding, front wall only
            z = lv["z0"] + 0.18
            while z < lv["z1"] - 0.05:
                gaps = sorted((f["x"], f["x"] + f["w"]) for f in S["frames"]
                              if f["side"] == "front" and f["z"] - 0.02 <= z <= f["z"] + f["h"] + 0.02)
                x = 0
                for g0, g1 in gaps + [(W, W)]:
                    if g0 - x > 0.05:
                        box("board", x, g0, -T / 2 - 0.012, -T / 2, z, z + 0.012, M["board"])
                    x = max(x, g1)
                z += 0.18
    box("roof", -0.6, W + 0.6, -0.6, D + 0.6, H["roof_z"], H["roof_z"] + 0.18, M["roof"])
    box("lawn", -30, W + 30, -30, D + 30, -0.05, 0, M["ground"])
    box("path", -2, W + 2, -2.2, -0.15, 0, 0.03, M["path"])
    for f in S["frames"]:
        place(frame(f, M), f, H)
    world(1.0)
    sun()
    span = max(W, 8)
    camera((W * 0.5, -span * 0.85, 2.6), (W * 0.5, 0, H["roof_z"] * 0.42), lens=32)
    out = Path(S["out"])
    out.mkdir(parents=True, exist_ok=True)
    render_to(out / "3D render.png", S)
    camera((-span * 0.28, -span * 0.62, 3.2), (W * 0.42, D * 0.25, H["roof_z"] * 0.45), lens=26)
    render_to(out / "3D render corner.png", S)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "design.blend"))


def _cutter(f, H, T):
    bpy.ops.mesh.primitive_cube_add(size=1)
    c = bpy.context.active_object
    c.name = "cut " + f["tag"]
    W, D = H["width"], H["depth"]
    w, h, x, z = f["w"], f["h"], f["x"], f["z"]
    c.scale = (w, T * 3, h) if f["side"] in ("front", "back") else (T * 3, w, h)
    bpy.ops.object.transform_apply(scale=True)
    if f["side"] == "front":
        c.location = (x + w / 2, 0, z + h / 2)
    elif f["side"] == "back":
        c.location = (W - x - w / 2, D, z + h / 2)
    elif f["side"] == "right":
        c.location = (W, x + w / 2, z + h / 2)
    else:
        c.location = (0, D - x - w / 2, z + h / 2)
    return c


# ------------------------------------------------------------------ the building from its massing (step 6)
def _mesh(name, verts, faces, material, coll=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    o.data.materials.append(material)
    return o


def _cuboid(name, x0, x1, y0, y1, z0, z1, material, coll=None):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return _mesh(name, v, f, material, coll)


def _nodes(m):
    m.use_nodes = True
    return m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes["Principled BSDF"]


def _coord(nt, links, expr):
    """A vector for a texture: 'wall' = (x+y, z), 'z' = height, 'x' / 'y' = one world axis."""
    tc = nt.new("ShaderNodeTexCoord")
    sep = nt.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["Object"], sep.inputs[0])
    comb = nt.new("ShaderNodeCombineXYZ")
    if expr == "wall":
        add = nt.new("ShaderNodeMath"); add.operation = "ADD"
        links.new(sep.outputs[0], add.inputs[0]); links.new(sep.outputs[1], add.inputs[1])
        links.new(add.outputs[0], comb.inputs[0]); links.new(sep.outputs[2], comb.inputs[1])
        return comb.outputs[0]
    return sep.outputs["XYZ".index(expr.upper())]


def brick_mat():
    m = bpy.data.materials.new("face brick")
    nt, links, b = _nodes(m)
    t = nt.new("ShaderNodeTexBrick")
    links.new(_coord(nt, links, "wall"), t.inputs["Vector"])
    t.inputs["Scale"].default_value = 1.0
    t.inputs["Brick Width"].default_value = 0.24
    t.inputs["Row Height"].default_value = 0.086
    t.inputs["Mortar Size"].default_value = 0.009
    t.inputs["Color1"].default_value = (0.52, 0.38, 0.27, 1)
    t.inputs["Color2"].default_value = (0.44, 0.31, 0.22, 1)
    t.inputs["Mortar"].default_value = (0.70, 0.68, 0.63, 1)
    t.offset, t.squash = 0.5, 1.0
    links.new(t.outputs["Color"], b.inputs["Base Color"])
    bump = nt.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35
    inv = nt.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    links.new(t.outputs["Fac"], inv.inputs[1]); links.new(inv.outputs[0], bump.inputs["Height"])
    links.new(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.85
    return m


def board_mat():
    m = bpy.data.materials.new("weatherboard")
    nt, links, b = _nodes(m)
    z = _coord(nt, links, "z")
    mod = nt.new("ShaderNodeMath"); mod.operation = "MODULO"; mod.inputs[1].default_value = 0.18
    links.new(z, mod.inputs[0])
    div = nt.new("ShaderNodeMath"); div.operation = "DIVIDE"; div.inputs[1].default_value = 0.18
    links.new(mod.outputs[0], div.inputs[0])
    ramp = nt.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (0.42, 0.43, 0.42, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.07, (0.86, 0.87, 0.85, 1)
    links.new(div.outputs[0], ramp.inputs[0]); links.new(ramp.outputs[0], b.inputs["Base Color"])
    bump = nt.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
    links.new(div.outputs[0], bump.inputs["Height"]); links.new(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.6
    return m


def roof_mat(axis, rgb=(0.17, 0.18, 0.18)):
    m = bpy.data.materials.new(f"corrugated roof {axis}")
    nt, links, b = _nodes(m)
    c = _coord(nt, links, axis)
    mul = nt.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 2 * math.pi / 0.076
    links.new(c, mul.inputs[0])
    sn = nt.new("ShaderNodeMath"); sn.operation = "SINE"; links.new(mul.outputs[0], sn.inputs[0])
    bump = nt.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.5
    links.new(sn.outputs[0], bump.inputs["Height"]); links.new(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Metallic"].default_value = 0.3
    b.inputs["Roughness"].default_value = 0.5
    return m


def lawn_mat():
    m = bpy.data.materials.new("lawn")
    nt, links, b = _nodes(m)
    n = nt.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 0.35
    n.inputs["Detail"].default_value = 8
    ramp = nt.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.07, 0.12, 0.035, 1)
    ramp.color_ramp.elements[1].color = (0.16, 0.21, 0.07, 1)
    links.new(n.outputs["Fac"], ramp.inputs[0]); links.new(ramp.outputs[0], b.inputs["Base Color"])
    fine = nt.new("ShaderNodeTexNoise"); fine.inputs["Scale"].default_value = 400
    bump = nt.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4
    links.new(fine.outputs["Fac"], bump.inputs["Height"]); links.new(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 1.0
    return m


def sky(sun_dir):
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree.nodes
    bg = nt["Background"]
    try:
        sk = nt.new("ShaderNodeTexSky")
        for t in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
            try:
                sk.sky_type = t
                break
            except TypeError:
                continue
        if hasattr(sk, "sun_disc"):
            sk.sun_disc = False
        if hasattr(sk, "sun_elevation"):
            sk.sun_elevation = math.radians(38)
        w.node_tree.links.new(sk.outputs[0], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.12
    except Exception:
        bg.inputs["Color"].default_value = (0.45, 0.62, 0.9, 1)
        bg.inputs["Strength"].default_value = 1.0
    bpy.ops.object.light_add(type="SUN")
    s = bpy.context.active_object
    s.name = "Sun"
    s.rotation_euler = Vector(sun_dir).to_track_quat("-Z", "Y").to_euler()
    s.data.energy = 3.2
    s.data.angle = math.radians(1.5)


def _gpu():
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for t in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = t
            except TypeError:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type != "CPU"]
            if gpus:
                for d in prefs.devices:
                    d.use = True
                return True
    except Exception:
        pass
    return False


def gable(name, v, r, wall_m, roof_m, coll):
    """A gable roof over a box: two sloping sheets, fascias, and the wall infill at each end."""
    x0, x1, y0, y1, z1 = v["x0"], v["x1"], v["y0"], v["y1"], v["z1"]
    p = math.radians(r.get("pitch_deg", 25))
    eo, go = r.get("eave_overhang_mm", 600) / 1000, r.get("gable_overhang_mm", 450) / 1000
    th = 0.06
    heel = max(0.15, eo * math.tan(p))   # eaves level with the top of the wall, as the elevations draw them
    along_x = (x1 - x0) >= (y1 - y0) if r.get("ridge", "long") == "long" else r.get("ridge") in ("east-west", "x")
    if not along_x:           # build along x, then swap axes
        x0, x1, y0, y1 = y0, y1, x0, x1
    sw = lambda P: [(q[1], q[0], q[2]) for q in P] if not along_x else P
    yc, half = (y0 + y1) / 2, (y1 - y0) / 2
    zr = z1 + heel + half * math.tan(p)
    ze = z1 + heel - eo * math.tan(p)
    a0, a1 = x0 - go, x1 + go
    for side, ye in (("A", y0 - eo), ("B", y1 + eo)):
        P = [(a0, ye, ze), (a1, ye, ze), (a1, yc, zr), (a0, yc, zr)]
        Q = [(q[0], q[1], q[2] + th / math.cos(p)) for q in P]
        verts = sw(P + Q)
        faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        _mesh(f"{name} roof {side}", verts, faces, roof_m, coll)
        _mesh(f"{name} fascia {side}", sw([(a0, ye - 0.02, ze - 0.2), (a1, ye - 0.02, ze - 0.2), (a1, ye + 0.03, ze - 0.2),
                                           (a0, ye + 0.03, ze - 0.2), (a0, ye - 0.02, ze + 0.03), (a1, ye - 0.02, ze + 0.03),
                                           (a1, ye + 0.03, ze + 0.03), (a0, ye + 0.03, ze + 0.03)]),
              [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], roof_m, coll)
    prof = [(y0, z1), (y1, z1), (y1, z1 + heel), (yc, zr), (y0, z1 + heel)]
    verts = [(x0, y, z) for y, z in prof] + [(x1, y, z) for y, z in prof]
    faces = [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5)] + [(i, (i + 1) % 5, (i + 1) % 5 + 5, i + 5) for i in range(5)]
    _mesh(f"{name} gable walls", sw(verts), faces, wall_m, coll)


def panel(f, m):
    """A plain opening that is not one of our frames (a garage door): ribbed panel in a dark frame."""
    bpy.ops.object.empty_add(location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = f["tag"]
    w, h = f["w"], f["h"]
    box("panel", 0.04, w - 0.04, 0.05, 0.08, 0, h - 0.04, m, root)
    z = 0.25
    while z < h - 0.1:
        box("rib", 0.04, w - 0.04, 0.035, 0.05, z, z + 0.03, m, root)
        z += 0.3
    box("head", 0, w, 0, 0.1, h - 0.05, h, m, root)
    box("jamb L", 0, 0.05, 0, 0.1, 0, h, m, root)
    box("jamb R", w - 0.05, w, 0, 0.1, 0, h, m, root)
    return root


def _cut_box(f, depth_in=1.2, out=0.3):
    """The hole a frame needs, as a box in world space, from its placement."""
    w, h = f["w"], f["h"]
    c, s = math.cos(f["rot"]), math.sin(f["rot"])
    pts = []
    for lx in (0, w):
        for ly in (-out, depth_in):
            pts.append((f["loc"][0] + lx * c - ly * s, f["loc"][1] + lx * s + ly * c))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys), max(f["loc"][2], 0.03), f["loc"][2] + h


def massing_house(S):
    reset()
    sc = bpy.context.scene
    cols = {}
    for n in ("Building", "Windows and doors", "Site", "Cameras and light"):
        cols[n] = bpy.data.collections.new(n); sc.collection.children.link(cols[n])
    M = materials(S)
    M["brick"], M["weatherboard"] = brick_mat(), board_mat()
    M["render"] = M.get("render")
    inside = mat("inside", (0.09, 0.085, 0.08), rough=1.0)
    coping = mat("coping", (0.17, 0.18, 0.18), rough=0.4, metal=0.5)
    solids = [v for v in S["volumes"] if not v.get("void")]
    voids = [v for v in S["volumes"] if v.get("void")]
    objs = []
    for v in solids:
        wm = M.get(v.get("wall"), M["brick"])
        o = _cuboid(v["name"], v["x0"], v["x1"], v["y0"], v["y1"], v["z0"], v["z1"], wm, cols["Building"])
        o.data.materials.append(inside)
        objs.append((v, o))
        r = v.get("roof") or {}
        if r.get("type") == "gable":
            along_x = (v["x1"] - v["x0"]) >= (v["y1"] - v["y0"])
            gable(v["name"], v, r, wm, roof_mat("x" if along_x else "y"), cols["Building"])
        elif r.get("type") == "flat_parapet":
            _cuboid(v["name"] + " coping", v["x0"] - 0.03, v["x1"] + 0.03, v["y0"] - 0.03, v["y1"] + 0.03,
                    v["z1"], v["z1"] + 0.05, coping, cols["Building"])
    cutters = []
    for k, v in enumerate(voids):
        c = _cuboid("void " + v["name"], v["x0"], v["x1"], v["y0"], v["y1"], v["z0"] + 0.03, v["z1"], M["brick"], cols["Building"])
        cutters.append((v["x0"], v["x1"], v["y0"], v["y1"], v["z0"] + 0.03, v["z1"], c))
    for f in S["frames"]:
        b = _cut_box(f)
        c = _cuboid("hole " + f["tag"], *b, inside, cols["Building"])
        cutters.append((*b, c))
    for x0, x1, y0, y1, z0, z1, c in cutters:
        c.hide_render = True; c.display_type = "WIRE"; c.hide_set(True)
        for v, o in objs:
            if x0 < v["x1"] and x1 > v["x0"] and y0 < v["y1"] and y1 > v["y0"] and z0 < v["z1"] and z1 > v["z0"]:
                bm = o.modifiers.new("hole " + c.name, "BOOLEAN")
                bm.operation, bm.object, bm.solver = "DIFFERENCE", c, "EXACT"
                try:
                    bm.material_mode = "TRANSFER"
                except (AttributeError, TypeError):
                    pass
    for f in S["frames"]:
        root = panel(f, coping) if f.get("panel") else frame(f, M)
        root.location = f["loc"]; root.rotation_euler[2] = f["rot"]
        for ob in [root] + list(root.children_recursive):
            for cl in ob.users_collection:
                cl.objects.unlink(ob)
            cols["Windows and doors"].objects.link(ob)
    # the site: lawn, a paved strip round the house, a few trees
    X0 = min(v["x0"] for v in solids); X1 = max(v["x1"] for v in solids)
    Y0 = min(v["y0"] for v in solids); Y1 = max(v["y1"] for v in solids)
    _cuboid("lawn", X0 - 400, X1 + 400, Y0 - 400, Y1 + 400, -0.05, 0, lawn_mat(), cols["Site"])
    for k, v in enumerate(solids):          # each slab a hair higher, so overlapping slabs never share a top face
        if v["z0"] < 0.5:
            _cuboid("paving", v["x0"] - 0.9, v["x1"] + 0.9, v["y0"] - 0.9, v["y1"] + 0.9, 0, 0.02 + 0.002 * k, M["path"], cols["Site"])
    for f in S["frames"]:
        if f.get("driveway"):
            fx, fy = f["loc"][0], f["loc"][1]
            nx, ny = math.sin(f["rot"]), -math.cos(f["rot"])      # outward normal of the wall
            ex, ey = fx + f["w"] * math.cos(f["rot"]), fy + f["w"] * math.sin(f["rot"])
            L = f["driveway"]
            pts = [(fx, fy), (ex, ey), (ex + nx * L, ey + ny * L), (fx + nx * L, fy + ny * L)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            _cuboid("driveway", min(xs) - 0.4, max(xs) + 0.4, min(ys) - 0.4, max(ys) + 0.4, 0, 0.045, M["path"], cols["Site"])
    leaf = mat("leaves", (0.16, 0.26, 0.10), rough=0.9)
    bark = mat("bark", (0.25, 0.21, 0.17), rough=1.0)
    for k, (tx, ty, ts) in enumerate([(X0 - 5, Y0 - 3, 1.0), (X1 + 4, Y0 - 1, 1.2), ((X0 + X1) / 2, Y0 - 7, 1.4),
                                      (X0 + 3, Y0 - 9, 1.1), (X1 - 2, Y0 - 8, 0.9)]):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.18 * ts, depth=4 * ts, location=(tx, ty, 2 * ts))
        t = bpy.context.active_object; t.name = f"tree {k} trunk"; t.data.materials.append(bark)
        for cl in t.users_collection: cl.objects.unlink(t)
        cols["Site"].objects.link(t)
        for j, (dx, dy, dz, r) in enumerate([(0, 0, 5.2, 2.4), (1.2, 0.5, 4.4, 1.8), (-1.1, -0.4, 4.6, 1.9), (0.2, 0.9, 6.2, 1.6)]):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r * ts, location=(tx + dx * ts, ty + dy * ts, dz * ts))
            l = bpy.context.active_object; l.name = f"tree {k} leaves {j}"; l.data.materials.append(leaf)
            bpy.ops.object.shade_smooth()
            for cl in l.users_collection: cl.objects.unlink(l)
            cols["Site"].objects.link(l)
    sky(S.get("sun_dir", (0.35, -0.65, -0.62)))
    sun_o = bpy.data.objects["Sun"]
    for cl in sun_o.users_collection: cl.objects.unlink(sun_o)
    cols["Cameras and light"].objects.link(sun_o)
    use_gpu = _gpu()
    bpy.context.view_layer.update()
    bb = [o.matrix_world @ Vector(c) for o in cols["Building"].objects if o.type == "MESH" and not o.hide_render for c in o.bound_box]
    S["fit_box"] = (min(p.x for p in bb), max(p.x for p in bb), min(p.y for p in bb), max(p.y for p in bb), max(p.z for p in bb))
    out = Path(S["out"]); out.mkdir(parents=True, exist_ok=True)
    first = None
    for vw in S["views"]:
        bpy.ops.object.camera_add(location=vw["loc"])
        cam = bpy.context.active_object
        cam.name = "Camera " + vw["name"]
        cam.rotation_euler = (Vector(vw["target"]) - Vector(vw["loc"])).to_track_quat("-Z", "Y").to_euler()
        if vw.get("ortho_scale"):
            cam.data.type = "ORTHO"; cam.data.ortho_scale = vw["ortho_scale"]
        else:
            cam.data.lens = vw.get("lens", 28)
        cam.data.clip_end = 300
        sc.render.resolution_x, sc.render.resolution_y = vw.get("size", S.get("size", [1600, 1000]))
        if vw.get("fit"):
            _fit(cam, S["fit_box"], vw.get("fill", 0.8), vw.get("centre_y", 0.47))
        cam.data.clip_end = 300
        for cl in cam.users_collection: cl.objects.unlink(cam)
        cols["Cameras and light"].objects.link(cam)
        sc.camera = cam
        first = first or cam
        if vw.get("file"):
            S2 = dict(S, size=vw.get("size", S.get("size")))
            render_to(out / vw["file"], S2, gpu=use_gpu)
    sc.camera = first
    _viewport_material_preview()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "design.blend"))


def _fit(cam, box, fill, cy_want):
    """Architectural framing: keep the camera level (straight verticals), zoom so the house fills the frame,
    and centre it with lens shift."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    X0, X1, Y0, Y1, Z1 = box
    pts = [Vector((x, y, z)) for x in (X0, X1) for y in (Y0, Y1) for z in (0, Z1)]
    loc = cam.location
    t = Vector(((X0 + X1) / 2, (Y0 + Y1) / 2, loc.z))
    cam.rotation_euler = (t - loc).to_track_quat("-Z", "Y").to_euler()
    W, H = sc.render.resolution_x, sc.render.resolution_y
    for _ in range(6):
        bpy.context.view_layer.update()
        q = [world_to_camera_view(sc, cam, p) for p in pts]
        xs, ys = [c.x for c in q], [c.y for c in q]
        sx, sy = max(xs) - min(xs), max(ys) - min(ys)
        k = min(fill / sx, fill / sy)
        cam.data.lens = max(12, min(80, cam.data.lens * k))
        bpy.context.view_layer.update()
        q = [world_to_camera_view(sc, cam, p) for p in pts]
        xs, ys = [c.x for c in q], [c.y for c in q]
        cam.data.shift_x += ((min(xs) + max(xs)) / 2 - 0.5) * (1 if W >= H else W / H)
        cam.data.shift_y += ((min(ys) + max(ys)) / 2 - cy_want) * (H / W if W >= H else 1)


def _viewport_material_preview():
    """So the .blend opens looking like the renders, through the first camera, not a grey box."""
    try:
        for scr in bpy.data.screens:
            for area in scr.areas:
                if area.type == "VIEW_3D":
                    sp = area.spaces[0]
                    sp.shading.type = "MATERIAL"
                    sp.region_3d.view_perspective = "CAMERA"
                    sp.clip_end = 1000
    except Exception:
        pass


# ------------------------------------------------------------------ one picture per product
def products(S):
    out = Path(S["out"])
    out.mkdir(parents=True, exist_ok=True)
    for f in S["frames"]:
        reset()
        M = materials(S)
        o = frame(f, M)
        o.location = (-f["w"] / 2, 0, 0)
        box("backdrop", -8, 8, 1.2, 1.3, -2, 8, mat("backdrop", (0.80, 0.82, 0.84), rough=1.0))
        box("floor", -8, 8, -6, 1.3, -0.02, 0, mat("floor", (0.9, 0.9, 0.89), rough=1.0))
        world(0.9, (1, 1, 1))
        sun((math.radians(40), 0, math.radians(-30)), 3.0)
        big = max(f["w"], f["h"])
        camera((big * 0.55, -big * 1.75, f["h"] * 0.6), (0, 0, f["h"] * 0.5), lens=45)
        render_to(out / f"{f['tag']}.png", S)


if __name__ == "__main__":
    S = args()
    {"house": house, "massing": massing_house, "products": products}[S["mode"]](S)
    print(json.dumps({"status": "ok", "out": S["out"]}))
