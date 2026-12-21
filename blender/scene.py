"""UZLL hero: procedural 3D truck (fura) + reach stacker (kran) scene for Blender 5.x.

Run headless:
    python scene.py --out still.png --res 1920x1080 --samples 128 --t 0.35
or with Blender:
    blender -b -P scene.py -- --out still.png

--t is the animation phase 0..1 (0 = container lifted high, 0.5 = container
set on the trailer, 1 = truck has driven off to the right).
"""
import argparse
import math
import sys

import bpy
from mathutils import Vector

# ---------------------------------------------------------------- args
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="/tmp/uzll_still.png")
ap.add_argument("--res", default="1920x1080")
ap.add_argument("--samples", type=int, default=128)
ap.add_argument("--t", type=float, default=0.35)
ap.add_argument("--blend", default="")
ap.add_argument("--view", default="hero", choices=["hero", "side"])
ap.add_argument("--stacker", default="gold", choices=["gold", "teal"])
args = ap.parse_args(argv)
RES_X, RES_Y = (int(v) for v in args.res.split("x"))

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
COL = scene.collection


# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.5, metal=0.0, coat=0.0, emit=None, emit_str=0.0, alpha=1.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.06
    b.inputs["Specular IOR Level"].default_value = spec
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_str
    return m


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


M = {
    "cab": mat("cab_paint", srgb("#0d0f12"), rough=0.22, metal=0.4, coat=1.0),
    "chassis": mat("chassis", srgb("#1a1b1d"), rough=0.55, metal=0.3),
    "steel": mat("steel", srgb("#5d6268"), rough=0.4, metal=0.85),
    "chrome": mat("chrome", srgb("#d8dadc"), rough=0.08, metal=1.0),
    "alu": mat("alu", srgb("#b9bcc0"), rough=0.25, metal=1.0),
    "tire": mat("tire", srgb("#111111"), rough=0.85, spec=0.3),
    "rim": mat("rim", srgb("#c9ccd0"), rough=0.2, metal=1.0),
    "glass": mat("glass", srgb("#0b1520"), rough=0.03, metal=0.0, coat=1.0, spec=1.0),
    "head": mat("headlight", srgb("#ffffff"), rough=0.05, emit=(1, .97, .9), emit_str=6),
    "tail": mat("taillight", srgb("#8a0000"), rough=0.1, emit=(1, 0.05, 0.02), emit_str=3),
    "amber": mat("amber", srgb("#ff9a00"), rough=0.1, emit=(1, .5, 0), emit_str=2),
    "black": mat("black_plastic", srgb("#0a0a0a"), rough=0.6),
    "stripe": mat("hazard_yellow", srgb("#f2c200"), rough=0.4),
    "stacker": mat("stacker_paint",
                   srgb("#f0a800") if args.stacker == "gold" else srgb("#1aa5a6"),
                   rough=0.3, metal=0.1, coat=0.6),
    "c_blue": mat("cont_blue", srgb("#1f3f7a"), rough=0.45, metal=0.35),
    "c_white": mat("cont_white", srgb("#d9dbdd"), rough=0.4, metal=0.3),
    "c_orange": mat("cont_orange", srgb("#c2481c"), rough=0.45, metal=0.3),
    "c_grey": mat("cont_grey", srgb("#7e848a"), rough=0.45, metal=0.3),
    "gold": mat("brand_gold", srgb("#c9a24a"), rough=0.25, metal=0.9),
}


# ---------------------------------------------------------------- primitives
def _finish(o, m, bevel, parent, segs=3):
    if m:
        o.data.materials.append(m)
    if bevel:
        mod = o.modifiers.new("bev", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
        mod.harden_normals = False
    if parent:
        o.parent = parent
    return o


def box(name, size, loc, m=None, bevel=0.02, rot=(0, 0, 0), parent=None, segs=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _finish(o, m, bevel, parent, segs)


def cyl(name, r, depth, loc, m=None, axis="Y", verts=48, bevel=0.0, parent=None, segs=3):
    rot = {"X": (0, math.pi / 2, 0), "Y": (math.pi / 2, 0, 0), "Z": (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    o = _finish(o, m, bevel, parent, segs)
    return o


def autosmooth(o, angle=35):
    pass  # all meshes get smooth-by-angle at the end of the build


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    o.location = loc
    COL.objects.link(o)
    if parent:
        o.parent = parent
    return o


def mesh_obj(name, verts, faces, m=None, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    if m:
        me.materials.append(m)
    if parent:
        o.parent = parent
    return o


# ---------------------------------------------------------------- wheel
def wheel(name, loc, r, w, axis="Y", parent=None, dual=False, rim_m=None):
    """Tyre with rounded shoulders, alloy rim, hub and nuts. Axis = axle direction."""
    rim_m = rim_m or M["rim"]
    root = empty(name, loc, parent)
    offs = [(-w * 0.52), (w * 0.52)] if dual else [0.0]
    for i, o in enumerate(offs):
        d = Vector((0, o, 0)) if axis == "Y" else Vector((o, 0, 0))
        t = cyl(f"{name}_tyre{i}", r, w, d, M["tire"], axis, 64, bevel=r * 0.16, parent=root, segs=5)
        autosmooth(t, 40)
        # tread grooves: thin dark rings
        for g in (-0.25, 0, 0.25):
            gd = d + (Vector((0, g * w, 0)) if axis == "Y" else Vector((g * w, 0, 0)))
            cyl(f"{name}_groove{i}{g}", r * 1.002, w * 0.05, gd, M["black"], axis, 64, parent=root)
    # outer face sign: rim sits on the +/- side facing outwards; draw on both sides
    for side in (-1, 1):
        off = side * (w * (1.05 if dual else 0.5))
        d = Vector((0, off, 0)) if axis == "Y" else Vector((off, 0, 0))
        cyl(f"{name}_rim{side}", r * 0.62, 0.04, d, rim_m, axis, 48, bevel=0.012, parent=root)
        cyl(f"{name}_hub{side}", r * 0.22, 0.09, d * 1.04, M["chrome"], axis, 32, bevel=0.02, parent=root)
        for k in range(8 if r > 0.6 else 10):
            a = k / (8 if r > 0.6 else 10) * math.tau
            p = (Vector((math.cos(a) * r * 0.32, 0, math.sin(a) * r * 0.32)) if axis == "Y"
                 else Vector((0, math.cos(a) * r * 0.32, math.sin(a) * r * 0.32)))
            cyl(f"{name}_nut{side}{k}", r * 0.035, 0.12, d * 1.05 + p, M["chrome"], axis, 8, parent=root)
        # rim hand-holes ring (dark)
        cyl(f"{name}_rimdark{side}", r * 0.5, 0.03, d * 1.02, M["chassis"], axis, 48, parent=root)
        cyl(f"{name}_rimface{side}", r * 0.42, 0.035, d * 1.03, rim_m, axis, 48, bevel=0.01, parent=root)
    return root


# ---------------------------------------------------------------- container (ISO 40ft)
CL, CW, CH = 12.192, 2.438, 2.591


def corrugated_wall(name, length, height, depth=0.036, period=0.278, m=None, parent=None, axis_len="X"):
    """Trapezoid corrugated sheet in the XZ plane, outward normal -Y."""
    prof = []
    n = int(length / period)
    p = length / n
    for i in range(n):
        x0 = -length / 2 + i * p
        prof += [(x0, 0), (x0 + p * 0.18, -depth), (x0 + p * 0.5, -depth), (x0 + p * 0.68, 0)]
    prof.append((length / 2, 0))
    verts, faces = [], []
    for (x, y) in prof:
        verts.append((x, y, -height / 2))
        verts.append((x, y, height / 2))
    for i in range(len(prof) - 1):
        a = i * 2
        faces.append((a, a + 2, a + 3, a + 1))
    o = mesh_obj(name, verts, faces, m, parent)
    if axis_len == "Y":
        o.rotation_euler = (0, 0, math.pi / 2)
    return o


def container(name, cx, cy, z0, m, parent=None, doors_x=-1, rot_z=0.0, label=""):
    root = empty(name, (cx, cy, z0), parent)
    root.rotation_euler.z = rot_z
    # frame: bottom & top side rails, corner posts, end rails
    rail = 0.16
    for sy in (-1, 1):
        y = sy * (CW / 2 - rail / 2)
        box(f"{name}_brail{sy}", (CL, rail, rail * 1.2), (0, y, rail * 0.6), m, 0.01, parent=root)
        box(f"{name}_trail{sy}", (CL, rail, rail * 0.8), (0, y, CH - rail * 0.4), m, 0.01, parent=root)
        # corrugated side wall
        w = corrugated_wall(f"{name}_side{sy}", CL - 0.36, CH - 0.32, m=m, parent=root)
        w.location = (0, sy * (CW / 2 - 0.05), CH / 2)
        if sy > 0:
            w.rotation_euler = (0, 0, math.pi)
        for sx in (-1, 1):
            x = sx * (CL / 2 - 0.09)
            box(f"{name}_post{sy}{sx}", (0.18, 0.18, CH), (x, y, CH / 2), m, 0.01, parent=root)
            for zc in (0.09, CH - 0.09):
                box(f"{name}_cast{sy}{sx}{zc}", (0.2, 0.2, 0.18), (sx * (CL / 2 - 0.1), sy * (CW / 2 - 0.1), zc),
                    M["chassis"], 0.01, parent=root)
    # roof
    box(f"{name}_roof", (CL - 0.2, CW - 0.2, 0.04), (0, 0, CH - 0.06), m, 0.005, parent=root)
    # floor/underside
    box(f"{name}_floor", (CL - 0.2, CW - 0.1, 0.12), (0, 0, 0.12), M["chassis"], 0.0, parent=root)
    # front wall (corrugated)
    fw = corrugated_wall(f"{name}_front", CW - 0.36, CH - 0.32, m=m, parent=root)
    fw.location = (-doors_x * (CL / 2 - 0.05), 0, CH / 2)
    fw.rotation_euler = (0, 0, math.pi / 2 * (-doors_x))
    # doors at the rear end
    dx = doors_x * (CL / 2 - 0.02)
    for sy in (-1, 1):
        box(f"{name}_door{sy}", (0.05, CW / 2 - 0.2, CH - 0.34), (dx, sy * (CW / 4 - 0.02), CH / 2), m, 0.01,
            parent=root)
        for k in (0.28, 0.82):
            yy = sy * (CW / 4 - 0.02) + (k - 0.55) * (CW / 2 - 0.2)
            cyl(f"{name}_bar{sy}{k}", 0.022, CH - 0.25, (dx + doors_x * 0.06, yy, CH / 2), M["steel"], "Z", 12,
                parent=root)
            for zz in (0.9, 1.6):
                box(f"{name}_handle{sy}{k}{zz}", (0.04, 0.04, 0.22), (dx + doors_x * 0.08, yy + 0.06, zz),
                    M["steel"], 0.005, parent=root)
        # door ribs
        for zz in (0.55, 1.3, 2.05):
            box(f"{name}_drib{sy}{zz}", (0.04, CW / 2 - 0.22, 0.05), (dx + doors_x * 0.03, sy * (CW / 4 - 0.02), zz),
                m, 0.005, parent=root)
    # top & bottom end rails
    for ex in (-1, 1):
        box(f"{name}_end_t{ex}", (0.16, CW, 0.22), (ex * (CL / 2 - 0.08), 0, CH - 0.11), m, 0.01, parent=root)
        box(f"{name}_end_b{ex}", (0.16, CW, 0.26), (ex * (CL / 2 - 0.08), 0, 0.13), m, 0.01, parent=root)
    # brand plate (gold) on the side
    box(f"{name}_plate", (1.2, 0.01, 0.42), (-CL / 2 + 1.5, -(CW / 2 + 0.005), CH - 0.55), M["gold"], 0.0,
        parent=root)
    if label:
        text(f"{name}_label", label, (0.6, -(CW / 2 + 0.03), CH / 2 + 0.05), 0.62, M["c_white"], root)
        text(f"{name}_sub", "LOGISTICS · CUSTOMS · LEGAL", (0.6, -(CW / 2 + 0.03), CH / 2 - 0.55), 0.22,
             M["gold"], root)
    return root


def text(name, body, loc, size, m, parent):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = 0.012
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    o = bpy.data.objects.new(name, cu)
    COL.objects.link(o)
    o.data.materials.append(m)
    o.parent = parent
    o.location = loc
    o.rotation_euler = (math.pi / 2, 0, 0)
    return o


# ---------------------------------------------------------------- tractor (cab-over)
def tractor(root):
    # chassis rails
    for sy in (-1, 1):
        box("tr_rail", (6.4, 0.12, 0.32), (4.6, sy * 0.45, 0.95), M["chassis"], 0.01, parent=root)
    # cab body
    cab = box("tr_cab", (2.3, 2.5, 2.55), (7.25, 0, 2.62), M["cab"], 0.12, parent=root, segs=5)
    autosmooth(cab)
    # roof spoiler
    box("tr_roof", (1.7, 2.3, 0.5), (7.1, 0, 4.12), M["cab"], 0.18, parent=root, segs=5)
    for sy in (-1, 1):
        box(f"tr_stripe{sy}", (2.1, 0.01, 0.08), (7.2, sy * 1.255, 1.95), M["gold"], 0.0, parent=root)
    # lower cab / grille area
    box("tr_lower", (0.22, 2.44, 1.2), (8.39, 0, 1.75), M["cab"], 0.06, parent=root)
    for i in range(6):
        box(f"tr_grille{i}", (0.03, 1.5, 0.06), (8.51, 0, 1.4 + i * 0.16), M["chrome"], 0.01, parent=root)
    # windscreen
    box("tr_wind", (0.05, 2.25, 1.05), (8.4, 0, 3.3), M["glass"], 0.04, rot=(0, math.radians(-6), 0), parent=root)
    box("tr_visor", (0.4, 2.45, 0.1), (8.5, 0, 3.93), M["cab"], 0.03, parent=root)
    # side windows
    for sy in (-1, 1):
        box(f"tr_sidewin{sy}", (0.95, 0.03, 0.85), (7.85, sy * 1.26, 3.3), M["glass"], 0.02, parent=root)
        # door seam & handle
        box(f"tr_door{sy}", (0.02, 0.02, 1.9), (7.2, sy * 1.26, 2.5), M["black"], 0, parent=root)
        box(f"tr_handle{sy}", (0.25, 0.03, 0.05), (7.5, sy * 1.265, 2.6), M["chrome"], 0.01, parent=root)
        # steps
        for k, z in enumerate((0.75, 1.15)):
            box(f"tr_step{sy}{k}", (0.6, 0.3, 0.05), (7.8, sy * 1.15, z), M["alu"], 0.01, parent=root)
        # mirrors
        cyl(f"tr_marm{sy}", 0.02, 0.45, (8.45, sy * 1.42, 3.6), M["black"], "Y", 8, parent=root)
        box(f"tr_mirror{sy}", (0.12, 0.2, 0.6), (8.5, sy * 1.6, 3.35), M["cab"], 0.04, parent=root)
        # headlights
        box(f"tr_head{sy}", (0.06, 0.42, 0.16), (8.52, sy * 0.95, 1.12), M["head"], 0.02, parent=root)
        box(f"tr_ind{sy}", (0.06, 0.14, 0.12), (8.52, sy * 1.18, 1.12), M["amber"], 0.02, parent=root)
        # fuel tank / side skirts
        cyl(f"tr_tank{sy}", 0.33, 1.3, (5.9, sy * 0.95, 0.9), M["alu"], "X", 48, bevel=0.03, parent=root)
        box(f"tr_skirt{sy}", (1.1, 0.06, 0.62), (4.65 + 0.0, sy * 1.2, 0.85), M["cab"], 0.03, parent=root)
        # exhaust / air tank
        cyl(f"tr_air{sy}", 0.16, 0.9, (5.0, sy * 0.85, 0.75), M["steel"], "X", 24, parent=root)
        # fenders
        box(f"tr_fender{sy}", (1.3, 0.38, 0.08), (3.75, sy * 1.06, 1.25), M["black"], 0.03, parent=root)
        box(f"tr_mudflap{sy}", (0.04, 0.38, 0.6), (3.05, sy * 1.06, 0.6), M["black"], 0.01, parent=root)
        box(f"tr_tail{sy}", (0.06, 0.3, 0.12), (2.95, sy * 1.0, 0.9), M["tail"], 0.01, parent=root)
    # bumper
    box("tr_bumper", (0.3, 2.5, 0.5), (8.4, 0, 0.92), M["cab"], 0.06, parent=root)
    # fifth wheel
    box("tr_5th", (1.0, 1.6, 0.14), (3.9, 0, 1.2), M["steel"], 0.03, parent=root)
    # behind-cab: air lines, catwalk
    box("tr_catwalk", (0.6, 1.2, 0.05), (5.6, 0, 1.18), M["alu"], 0.01, parent=root)
    # wheels
    wheel("tr_wf_l", (7.55, -1.03, 0.53), 0.53, 0.33, "Y", root)
    wheel("tr_wf_r", (7.55, 1.03, 0.53), 0.53, 0.33, "Y", root)
    wheel("tr_wr_l", (3.75, -0.82, 0.53), 0.53, 0.3, "Y", root, dual=True)
    wheel("tr_wr_r", (3.75, 0.82, 0.53), 0.53, 0.3, "Y", root, dual=True)


# ---------------------------------------------------------------- skeletal container trailer
def trailer(root):
    # main beams
    for sy in (-1, 1):
        box(f"tl_beam{sy}", (12.0, 0.14, 0.38), (-1.0, sy * 0.5, 1.05), M["chassis"], 0.01, parent=root)
    # gooseneck front
    box("tl_goose", (2.6, 1.2, 0.26), (3.7, 0, 1.38), M["chassis"], 0.02, parent=root)
    # cross members
    for x in (-6.9, -4.4, -1.6, 1.5, 4.9):
        box(f"tl_cross{x}", (0.24, CW, 0.18), (x, 0, 1.3), M["chassis"], 0.01, parent=root)
    # rear bumper & lights
    box("tl_rear", (0.15, 2.4, 0.14), (-7.05, 0, 0.75), M["chassis"], 0.01, parent=root)
    for sy in (-1, 1):
        box(f"tl_tail{sy}", (0.06, 0.4, 0.12), (-7.12, sy * 0.95, 0.75), M["tail"], 0.01, parent=root)
        # landing gear
        box(f"tl_leg{sy}", (0.14, 0.14, 0.85), (2.2, sy * 0.75, 0.62), M["steel"], 0.01, parent=root)
        box(f"tl_foot{sy}", (0.3, 0.3, 0.06), (2.2, sy * 0.75, 0.2), M["steel"], 0.01, parent=root)
        # side marker lights
        for x in (-6, -2.5, 1.0, 4.4):
            box(f"tl_mark{sy}{x}", (0.08, 0.03, 0.05), (x, sy * 0.58, 0.9), M["amber"], 0.0, parent=root)
        # axle fenders
        box(f"tl_fender{sy}", (3.9, 0.5, 0.05), (-5.15, sy * 1.0, 1.15), M["black"], 0.01, parent=root)
    for i, x in enumerate((-3.85, -5.16, -6.47)):
        wheel(f"tl_w{i}_l", (x, -0.82, 0.5), 0.5, 0.3, "Y", root, dual=True)
        wheel(f"tl_w{i}_r", (x, 0.82, 0.5), 0.5, 0.3, "Y", root, dual=True)


# ---------------------------------------------------------------- reach stacker (oriented along -Y = its front)
def reach_stacker(root):
    S = M["stacker"]
    # main frame: front at y=0 (local), rear at y=+8.6
    box("rs_frame", (3.0, 7.6, 1.3), (0, 4.4, 1.55), S, 0.08, parent=root)
    box("rs_frontbeam", (3.6, 0.6, 0.9), (0, 0.6, 1.4), S, 0.06, parent=root)
    # counterweight at rear
    cw = box("rs_cw", (3.3, 1.5, 2.3), (0, 8.6, 1.85), S, 0.18, parent=root, segs=4)
    for i in range(3):
        box(f"rs_cwstripe{i}", (3.32, 0.12, 0.12), (0, 9.36, 1.2 + i * 0.5), M["black"], 0.01, parent=root)
    # engine hood
    box("rs_hood", (2.6, 2.6, 0.8), (0, 6.9, 2.55), S, 0.1, parent=root)
    for i in range(6):
        box(f"rs_vent{i}", (0.03, 1.8, 0.4), (1.31, 6.9 - 0.9 + 1.8 / 2, 2.55) if False else
            (1.31, 6.1 + i * 0.3, 2.55), M["black"], 0.0, parent=root)
    # cab (off-centre to the +X side like real machines)
    cab = empty("rs_cab", (0.85, 4.6, 2.2), root)
    box("rs_cabbase", (1.3, 1.9, 0.3), (0, 0, 0.0), S, 0.04, parent=cab)
    box("rs_cabroof", (1.42, 2.05, 0.14), (0, -0.05, 2.25), S, 0.05, parent=cab)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(f"rs_cabpost{sx}{sy}", (0.08, 0.08, 2.1), (sx * 0.62, sy * 0.9, 1.15), M["black"], 0.02, parent=cab)
    box("rs_cabglass", (1.2, 1.76, 2.0), (0, 0, 1.15), M["glass"], 0.04, parent=cab)
    box("rs_beacon", (0.2, 0.2, 0.15), (0.4, 0.5, 2.4), M["amber"], 0.04, parent=cab)
    # hazard stripes on front beam
    for i in range(7):
        box(f"rs_haz{i}", (0.2, 0.02, 0.9), (-1.5 + i * 0.5, 0.29, 1.4), M["black"] if i % 2 else M["stripe"], 0.0,
            rot=(0, math.radians(35), 0), parent=root)
    # wheels: big dual front drive axle, single rear steer axle
    for sx in (-1, 1):
        wheel(f"rs_wf{sx}", (sx * 1.55, 1.3, 0.85), 0.85, 0.48, "X", root, dual=True, rim_m=M["stacker"])
        wheel(f"rs_wr{sx}", (sx * 1.45, 7.5, 0.75), 0.75, 0.5, "X", root, rim_m=M["stacker"])
        box(f"rs_fender{sx}", (1.1, 2.1, 0.08), (sx * 1.75, 1.3, 1.85), M["black"], 0.03, parent=root)
        box(f"rs_rfender{sx}", (0.6, 1.8, 0.08), (sx * 1.6, 7.5, 1.65), M["black"], 0.03, parent=root)
        # lights
        box(f"rs_lamp{sx}", (0.18, 0.05, 0.12), (sx * 1.3, 0.28, 1.9), M["head"], 0.02, parent=root)
    # boom pivot towers at rear of the frame (left side, beside the cab)
    for sx in (-1, 1):
        box(f"rs_tower{sx}", (0.18, 1.2, 1.4), (-0.45 + sx * 0.5, 7.3, 2.75), S, 0.03, parent=root)
    cyl("rs_pivot", 0.16, 1.3, (-0.45, 7.3, 3.25), M["steel"], "X", 24, parent=root)


def boom(root, pivot, tip, spreader_len=CL):
    """Telescopic boom from pivot to tip (world-ish coords within root), plus spreader under tip."""
    S = M["stacker"]
    p, t = Vector(pivot), Vector(tip)
    d = t - p
    L = d.length
    ang = math.atan2(d.z, -d.y)  # boom points toward -Y
    mid_outer = p + d * 0.32
    outer = box("rs_boom_outer", (0.78, L * 0.66, 0.95), mid_outer, S, 0.05,
                rot=(-ang, 0, 0), parent=root)
    mid_inner = p + d * 0.78
    box("rs_boom_inner", (0.62, L * 0.48, 0.78), mid_inner, S, 0.04, rot=(-ang, 0, 0), parent=root)
    # dark joint band
    box("rs_boom_band", (0.8, 0.12, 0.97), p + d * 0.645, M["black"], 0.01, rot=(-ang, 0, 0), parent=root)
    # side text plate (gold)
    box("rs_boom_plate", (0.01, L * 0.25, 0.4), p + d * 0.33 + Vector((0.4, 0, 0)), M["gold"], 0, rot=(-ang, 0, 0),
        parent=root)
    # lift cylinders from frame to boom
    base = Vector((p.x, 3.3, 2.15))
    att = p + d * 0.5 + Vector((0, 0, -0.4))
    cd = att - base
    for sx in (-0.28, 0.28):
        b0 = base + Vector((sx, 0, 0))
        a0 = att + Vector((sx, 0, 0))
        mid = (b0 + a0) / 2
        c = cyl(f"rs_cyl{sx}", 0.14, cd.length * 0.6, b0 + cd * 0.3, S, "Z", 24, parent=root)
        c.rotation_euler = (math.atan2(-cd.y, cd.z) * -1, 0, 0)
        c.rotation_euler = (-math.atan2(cd.y, cd.z), 0, 0)
        r = cyl(f"rs_rod{sx}", 0.08, cd.length * 0.5, b0 + cd * 0.75, M["chrome"], "Z", 16, parent=root)
        r.rotation_euler = (-math.atan2(cd.y, cd.z), 0, 0)
        # fix: cylinders were created with axis Z already applied; rotation tilts them from Z toward -Y
    # rotator + spreader hanging under the tip
    head = t + Vector((0, 0, -0.55))
    box("rs_rotator", (0.9, 0.9, 0.5), head, M["black"], 0.05, parent=root)
    cyl("rs_rotring", 0.5, 0.16, head + Vector((0, 0, -0.3)), M["steel"], "Z", 32, parent=root)
    spz = head.z - 0.55
    box("rs_spreader", (spreader_len, 0.62, 0.38), (t.x, t.y, spz), S, 0.03, parent=root)
    box("rs_spreader_mid", (2.2, 1.6, 0.4), (t.x, t.y, spz), S, 0.04, parent=root)
    for sx in (-1, 1):
        box(f"rs_spend{sx}", (0.32, CW, 0.3), (t.x + sx * (spreader_len / 2 - 0.16), t.y, spz - 0.02), S, 0.03,
            parent=root)
        for sy in (-1, 1):
            box(f"rs_flipper{sx}{sy}", (0.22, 0.22, 0.26),
                (t.x + sx * (spreader_len / 2 - 0.1), t.y + sy * (CW / 2 - 0.1), spz - 0.2), M["stripe"], 0.02,
                parent=root)
    return spz - 0.17  # z of container top when gripped


# ---------------------------------------------------------------- build scene
t = max(0.0, min(1.0, args.t))
# phases: lift (0..0.5) container lowers from high onto trailer; drive (0.5..1) truck moves +X
lower = min(t / 0.5, 1.0)
lower = 0.5 - 0.5 * math.cos(lower * math.pi)
drive = max(0.0, (t - 0.5) / 0.5)
drive = drive * drive * (3 - 2 * drive)
truck_x = drive * 26.0

truck = empty("TRUCK", (truck_x, 0, 0))
tractor(truck)
trailer(truck)

CONT_X = -1.0  # container centre on trailer (local x)
deck = 1.39
cont_z_loaded = deck
cont_z_high = deck + 2.6
cz = cont_z_high + (cont_z_loaded - cont_z_high) * lower

# reach stacker stands behind the truck (+Y), facing -Y, centred on the container
RS_X = CONT_X
rs = empty("STACKER", (RS_X, 3.2, 0))
rs.rotation_euler.z = math.pi / 2  # local Y -> world -X ... rotate so the boom runs across the truck
rs.rotation_euler.z = 0
reach_stacker(rs)
# boom from pivot (local) to tip above container centre (local y = -3.2 -> world y = 0)
tip_z = cz + CH + 0.17 + 0.55 + 0.55 + 0.17 if True else 0
grip_top = None
pivot = (-0.45, 7.3, 3.25)
tip = (-0.45 + 0.45 * 0, -3.2, cz + CH + 1.27)
tip = (0.0, -3.2, cz + CH + 1.27)
boom_z = boom(rs, pivot, tip, spreader_len=CL)

if t < 0.5 or True:
    # container: attached to truck once loaded, otherwise hangs from spreader (world placement)
    if t <= 0.5:
        c = container("CONT_main", RS_X, 0, cz, M["c_blue"], doors_x=-1, label="UZ LEGAL LOGISTIC")
    else:
        c = container("CONT_main", CONT_X, 0, deck, M["c_blue"], parent=truck, doors_x=-1, label="UZ LEGAL LOGISTIC")

# yard: background stacks
yard = [
    (-21.0, 16.0, 0, "c_white"), (-21.0, 16.0, CH, "c_orange"),
    (-21.0, 18.6, 0, "c_grey"), (-21.0, 18.6, CH, "c_white"),
]
for i, (x, y, z, mc) in enumerate(yard):
    container(f"yard{i}", x, y, z, M[mc], doors_x=1 if i % 2 else -1)

# ground: shadow catcher
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
ground = bpy.context.active_object
ground.name = "ground"
ground.is_shadow_catcher = True
gm = mat("ground", (0.8, 0.8, 0.8), rough=0.9)
ground.data.materials.append(gm)

# smooth by angle on every mesh except the corrugated sheets (keep them crisp)
bpy.ops.object.select_all(action="DESELECT")
for o in scene.objects:
    if o.type == "MESH" and o is not ground:
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))

# ---------------------------------------------------------------- lights & world
world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
bg = wn["Background"]
bg.inputs["Color"].default_value = (1, 1, 1, 1)
bg.inputs["Strength"].default_value = 0.35

sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 3.0
sun.angle = math.radians(6)
so = bpy.data.objects.new("sun", sun)
COL.objects.link(so)
so.rotation_euler = (math.radians(38), math.radians(8), math.radians(-35))

key = bpy.data.lights.new("key", "AREA")
key.energy = 9000
key.size = 20
ko = bpy.data.objects.new("key", key)
COL.objects.link(ko)
ko.location = (10, -22, 16)
ko.rotation_euler = (math.radians(55), 0, math.radians(25))

rim = bpy.data.lights.new("rim", "AREA")
rim.energy = 6000
rim.size = 15
ro = bpy.data.objects.new("rim", rim)
COL.objects.link(ro)
ro.location = (-12, 18, 12)
ro.rotation_euler = (math.radians(-55), 0, math.radians(200))

# ---------------------------------------------------------------- camera
cam = bpy.data.cameras.new("cam")
cam.lens = 42
cam.sensor_width = 36
co = bpy.data.objects.new("cam", cam)
COL.objects.link(co)
co.location = (23.0, -19.0, 12.5)
target = empty("cam_target", (-0.5, 3.5, 2.6))
con = co.constraints.new("TRACK_TO")
con.target = target
con.track_axis = "TRACK_NEGATIVE_Z"
con.up_axis = "UP_Y"
scene.camera = co
if args.view == "side":
    # flat side view that matches the current site layout: ground line at 83% of frame height
    co.constraints.remove(con)
    cam.type = "ORTHO"
    cam.ortho_scale = 34.0
    h = cam.ortho_scale * RES_Y / RES_X
    co.location = (2.0, -60.0, h * (0.83 - 0.5))
    co.rotation_euler = (math.pi / 2, 0, 0)

# ---------------------------------------------------------------- render settings
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.max_bounces = 6
scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.film_transparent = True
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.filepath = args.out
if args.blend:
    bpy.ops.wm.save_as_mainfile(filepath=args.blend)
bpy.ops.render.render(write_still=True)
print("WROTE", args.out)
