"""
Multi-layer realistic street ground construction with strict 1.5mm vertical layer
offsets to prevent z-fighting while leaving zero visible gaps:

  Layer 0 (Z = 0.0000 m): Asphalt base roadway with subtle drainage crown camber
  Layer 1 (Z = +0.0015 m): Thermoplastic crosswalk stripes & stop lines (+1.5mm)
  Layer 2 (Z = +0.0030 m): Transparent reflective puddle sheets (+1.5mm above paint)
  Layer 3 (Z = 0.000..0.150 m): Individual beveled granite curb blocks + rounded corner
                                + recessed cast-iron gutter storm drain grate
  Layer 4 (Z = +0.1500 m): Concrete paver sidewalk + yellow tactile guide strip
  Layer 5 (Z = +0.1515 m): Thin sidewalk rain puddle patches (+1.5mm above sidewalk)
"""

import math
from typing import Dict, List, Tuple

import bmesh
import bpy
from mathutils import Vector

import config


def _link_obj(col: bpy.types.Collection, name: str, mesh: bpy.types.Mesh, mat: bpy.types.Material) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _make_plane_mesh(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z: float,
    subdiv_x: int = 1,
    subdiv_y: int = 1,
    z_fn=None,
) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    grid = []
    for iy in range(subdiv_y + 1):
        row = []
        v = iy / float(subdiv_y)
        y = y0 + (y1 - y0) * v
        for ix in range(subdiv_x + 1):
            u = ix / float(subdiv_x)
            x = x0 + (x1 - x0) * u
            zz = z_fn(x, y, z) if z_fn else z
            row.append(bm.verts.new((x, y, zz)))
        grid.append(row)

    bm.verts.ensure_lookup_table()
    for iy in range(subdiv_y):
        for ix in range(subdiv_x):
            v00 = grid[iy][ix]
            v10 = grid[iy][ix + 1]
            v11 = grid[iy + 1][ix + 1]
            v01 = grid[iy + 1][ix]
            f = bm.faces.new((v00, v10, v11, v01))
            f.smooth = True
            u0, u1 = ix / float(subdiv_x), (ix + 1) / float(subdiv_x)
            vv0, vv1 = iy / float(subdiv_y), (iy + 1) / float(subdiv_y)
            f.loops[0][uv_layer].uv = (u0, vv0)
            f.loops[1][uv_layer].uv = (u1, vv0)
            f.loops[2][uv_layer].uv = (u1, vv1)
            f.loops[3][uv_layer].uv = (u0, vv1)

    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _make_puddle_disc(
    name: str,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    z: float,
    rot_rad: float = 0.0,
    seed: int = 1,
    segments: int = 40,
) -> bpy.types.Mesh:
    """Create an organic multi-lobe flat puddle water film at exact elevation z."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    center = bm.verts.new((cx, cy, z))
    ring = []
    ca, sa = math.cos(rot_rad), math.sin(rot_rad)
    for i in range(segments):
        ang = 2.0 * math.pi * i / segments
        # Smooth organic puddle shoreline (never a rigid circle or rectangle)
        lobe = (
            1.0
            + 0.18 * math.sin(2.0 * ang + seed * 1.3)
            + 0.11 * math.cos(3.0 * ang - seed * 0.7)
            + 0.06 * math.sin(5.0 * ang + seed * 2.1)
        )
        lx = rx * lobe * math.cos(ang)
        ly = ry * lobe * math.sin(ang)
        wx = cx + lx * ca - ly * sa
        wy = cy + lx * sa + ly * ca
        ring.append(bm.verts.new((wx, wy, z)))

    for i in range(segments):
        v1 = ring[i]
        v2 = ring[(i + 1) % segments]
        f = bm.faces.new((center, v1, v2))
        f.smooth = True

    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _make_box_mesh(name: str, size: Tuple[float, float, float], bevel: float = 0.008) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _build_sidewalk_mesh(name: str, z_top: float, z_bot: float) -> bpy.types.Mesh:
    """
    Create the L-shaped corner sidewalk platform with a smooth curved corner
    matching CURB_CORNER_RADIUS = 1.2m so it sits flush inside the granite curb.
    """
    r = config.CURB_CORNER_RADIUS
    cw = config.CURB_WIDTH
    # Inner face of curb runs along Y = cw (for X >= r) and X = cw (for Y >= r),
    # with corner arc centered at (r, r) of radius (r - cw).
    r_in = max(0.2, r - cw)
    x_max = config.ROAD_X_MAX
    y_max = config.ROAD_Y_MAX

    pts_2d: List[Tuple[float, float]] = []
    # Corner arc from angle pi (left, X = r - r_in = cw, Y = r) to 1.5*pi (bottom, X = r, Y = cw)
    arc_steps = 12
    for i in range(arc_steps + 1):
        ang = math.pi + (0.5 * math.pi) * (i / float(arc_steps))
        pts_2d.append((r + r_in * math.cos(ang), r + r_in * math.sin(ang)))

    # Continue along front curb inner edge to x_max, up to y_max, left to cw
    pts_2d.append((x_max, cw))
    pts_2d.append((x_max, y_max))
    pts_2d.append((cw, y_max))

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    top_verts = [bm.verts.new((px, py, z_top)) for px, py in pts_2d]
    bot_verts = [bm.verts.new((px, py, z_bot)) for px, py in pts_2d]

    bm.faces.new(top_verts)
    bm.faces.new(list(reversed(bot_verts)))
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot_verts[i], bot_verts[j], top_verts[j], top_verts[i]))

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _build_curb_arc_segment(
    name: str,
    cx: float,
    cy: float,
    r_outer: float,
    r_inner: float,
    ang0: float,
    ang1: float,
    z0: float,
    z1: float,
) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    steps = 4
    o_bot, o_top, i_bot, i_top = [], [], [], []
    for s in range(steps + 1):
        a = ang0 + (ang1 - ang0) * (s / float(steps))
        ca, sa = math.cos(a), math.sin(a)
        o_bot.append(bm.verts.new((cx + r_outer * ca, cy + r_outer * sa, z0)))
        o_top.append(bm.verts.new((cx + r_outer * ca, cy + r_outer * sa, z1)))
        i_bot.append(bm.verts.new((cx + r_inner * ca, cy + r_inner * sa, z0)))
        i_top.append(bm.verts.new((cx + r_inner * ca, cy + r_inner * sa, z1)))

    for s in range(steps):
        bm.faces.new((o_top[s], o_top[s + 1], i_top[s + 1], i_top[s]))
        bm.faces.new((o_bot[s], o_bot[s + 1], o_top[s + 1], o_top[s]))
        bm.faces.new((i_bot[s + 1], i_bot[s], i_top[s], i_top[s + 1]))
    # End caps
    bm.faces.new((o_bot[0], o_top[0], i_top[0], i_bot[0]))
    bm.faces.new((o_bot[-1], i_bot[-1], i_top[-1], o_top[-1]))

    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.008, segments=1, affect="EDGES", clamp_overlap=True)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_street_ground(scene: bpy.types.Scene, mats: Dict[str, bpy.types.Material], frustum) -> bpy.types.Collection:
    """Build all 6 vertically separated street & sidewalk layers."""
    col = bpy.data.collections.new("Street_Ground")
    scene.collection.children.link(col)

    # -----------------------------------------------------------------------
    # Layer 0: Asphalt Base Roadway (Z = 0.0000 m, flat datum in crosswalk zone,
    # subtle micro undulation outside so layers keep exact 1.5mm vertical separation)
    # -----------------------------------------------------------------------
    asphalt_mesh = _make_plane_mesh(
        "Layer0_AsphaltBase",
        config.ROAD_X_MIN,
        config.ROAD_X_MAX,
        config.ROAD_Y_MIN,
        config.ROAD_Y_MAX,
        config.Z_ASPHALT_BASE,
        subdiv_x=24,
        subdiv_y=24,
    )
    asphalt_obj = _link_obj(col, "Layer0_AsphaltBase", asphalt_mesh, mats["wet_asphalt"])
    asphalt_obj["ground_layer"] = 0
    asphalt_obj["elevation_m"] = config.Z_ASPHALT_BASE

    # -----------------------------------------------------------------------
    # Layer 1: Multi-Scale Hard-Threshold Crosswalk Paint & Stop Line (+1.5mm)
    # -----------------------------------------------------------------------
    # Front crosswalk spanning Y in [-3.40, -0.50], X in [-0.20, 6.20] (8 stripes)
    stripe_w = 0.45
    stripe_gap = 0.45
    stripe_pitch = stripe_w + stripe_gap
    for i in range(8):
        x0 = -0.35 + i * stripe_pitch
        x1 = x0 + stripe_w
        y0, y1 = -3.60, -0.45
        if frustum.query_box(f"CrosswalkFront_{i}", (x0, y0, 0.0), (x1, y1, 0.01)):
            m = _make_plane_mesh(
                f"Layer1_CrosswalkFront_{i}", x0, x1, y0, y1, config.Z_CROSSWALK_PAINT, 2, 6
            )
            obj = _link_obj(col, f"Layer1_CrosswalkFront_{i}", m, mats["crosswalk_paint"])
            obj["ground_layer"] = 1
            obj["elevation_m"] = config.Z_CROSSWALK_PAINT

    # Side-street crosswalk spanning X in [-3.60, -0.45], Y in [1.40, 6.20] (5 stripes)
    for i in range(6):
        y0 = 1.35 + i * stripe_pitch
        y1 = y0 + stripe_w
        x0, x1 = -3.60, -0.45
        if frustum.query_box(f"CrosswalkSide_{i}", (x0, y0, 0.0), (x1, y1, 0.01)):
            m = _make_plane_mesh(
                f"Layer1_CrosswalkSide_{i}", x0, x1, y0, y1, config.Z_CROSSWALK_PAINT, 6, 2
            )
            obj = _link_obj(col, f"Layer1_CrosswalkSide_{i}", m, mats["crosswalk_paint"])
            obj["ground_layer"] = 1
            obj["elevation_m"] = config.Z_CROSSWALK_PAINT

    # Stop line before front crosswalk (X = -4.20 .. -4.55, Y = -4.8 .. -0.3)
    if frustum.query_box("RoadStopLine_Front", (-4.55, -5.2, 0.0), (-4.15, -0.3, 0.01)):
        m = _make_plane_mesh("Layer1_StopLine", -4.55, -4.18, -5.20, -0.35, config.Z_CROSSWALK_PAINT, 2, 6)
        obj = _link_obj(col, "Layer1_StopLine", m, mats["crosswalk_paint"])
        obj["ground_layer"] = 1
        obj["elevation_m"] = config.Z_CROSSWALK_PAINT

    # Yellow/white dashed lane center line along Front Street (Y = -4.65)
    for i in range(4):
        x0 = -1.8 + i * 3.4
        x1 = x0 + 1.85
        if frustum.query_box(f"CenterLine_{i}", (x0, -4.8, 0.0), (x1, -4.5, 0.01)):
            m = _make_plane_mesh(f"Layer1_CenterLine_{i}", x0, x1, -4.74, -4.58, config.Z_CROSSWALK_PAINT, 3, 1)
            obj = _link_obj(col, f"Layer1_CenterLine_{i}", m, mats["crosswalk_paint"])
            obj["ground_layer"] = 1
            obj["elevation_m"] = config.Z_CROSSWALK_PAINT

    # -----------------------------------------------------------------------
    # Layer 2: Transparent Reflective Rain Puddle Films (+3.0mm above asphalt,
    # strictly +1.5mm above crosswalk paint so zero z-fighting & zero seams!)
    # -----------------------------------------------------------------------
    road_puddles = [
        # (name, cx, cy, rx, ry, rot_deg, seed)
        ("Puddle_ForegroundCrosswalk_A", 0.35, -2.55, 2.15, 1.25, 14.0, 11),
        ("Puddle_ForegroundCrosswalk_B", -2.35, -4.10, 1.95, 1.30, -18.0, 23),
        ("Puddle_CurbGutter_Front", 3.90, -0.78, 2.35, 0.62, 4.0, 37),
        ("Puddle_CurbGutter_Corner", -0.72, 0.55, 0.85, 1.55, -12.0, 49),
        ("Puddle_MidIntersection", 3.60, -3.40, 2.40, 1.35, 22.0, 61),
        ("Puddle_SideStreet", -2.10, 3.20, 1.45, 2.10, 8.0, 73),
        ("Puddle_RightApproach", 8.10, -1.60, 2.20, 1.15, -8.0, 85),
    ]
    for pname, cx, cy, rx, ry, rot_d, seed in road_puddles:
        if frustum.query_box(pname, (cx - rx, cy - ry, 0.0), (cx + rx, cy + ry, 0.02)):
            pm = _make_puddle_disc(
                f"Layer2_{pname}", cx, cy, rx, ry, config.Z_ROAD_PUDDLE_FILM, math.radians(rot_d), seed
            )
            pobj = _link_obj(col, f"Layer2_{pname}", pm, mats["puddle_water"])
            pobj["ground_layer"] = 2
            pobj["elevation_m"] = config.Z_ROAD_PUDDLE_FILM

    # -----------------------------------------------------------------------
    # Layer 3: Individual Beveled Granite Curb Blocks (Z = 0.000..0.150 m)
    # -----------------------------------------------------------------------
    cw = config.CURB_WIDTH
    ch = config.CURB_HEIGHT
    r = config.CURB_CORNER_RADIUS
    gap = 0.008  # 8mm real mortar expansion joint

    # Curved corner curb blocks (4 radial blocks wrapping 90 deg corner)
    for i in range(4):
        a0 = math.pi + i * (0.5 * math.pi / 4.0) + 0.006
        a1 = math.pi + (i + 1) * (0.5 * math.pi / 4.0) - 0.006
        cm = _build_curb_arc_segment(f"Layer3_CurbCorner_{i}", r, r, r, r - cw, a0, a1, 0.0, ch)
        cobj = _link_obj(col, f"Layer3_CurbCorner_{i}", cm, mats["granite_curb"])
        cobj["ground_layer"] = 3

    # Straight front curb blocks along Y in [0, cw], X from r to 16.5
    curb_block_mesh_x = _make_box_mesh("CurbBlockX_Mesh", (config.CURB_BLOCK_LEN - gap, cw, ch), bevel=0.008)
    for i in range(16):
        bx = r + (i + 0.5) * config.CURB_BLOCK_LEN
        if frustum.query_box(f"CurbFront_{i}", (bx - 0.5, 0.0, 0.0), (bx + 0.5, cw, ch)):
            cobj = _link_obj(col, f"Layer3_CurbFront_{i}", curb_block_mesh_x, mats["granite_curb"])
            cobj.location = (bx, cw * 0.5, ch * 0.5)
            cobj["ground_layer"] = 3

    # Straight side curb blocks along X in [0, cw], Y from r to 14.5
    curb_block_mesh_y = _make_box_mesh("CurbBlockY_Mesh", (cw, config.CURB_BLOCK_LEN - gap, ch), bevel=0.008)
    for i in range(14):
        by = r + (i + 0.5) * config.CURB_BLOCK_LEN
        if frustum.query_box(f"CurbSide_{i}", (0.0, by - 0.5, 0.0), (cw, by + 0.5, ch)):
            cobj = _link_obj(col, f"Layer3_CurbSide_{i}", curb_block_mesh_y, mats["granite_curb"])
            cobj.location = (cw * 0.5, by, ch * 0.5)
            cobj["ground_layer"] = 3

    # Cast-iron gutter storm drain grate (雨水篦子) right beside puddle at front curb
    if frustum.query_box("StormDrainGrate", (2.1, -0.45, 0.0), (2.8, 0.0, 0.03)):
        frame_m = _make_box_mesh("StormDrainFrame", (0.62, 0.36, 0.012), bevel=0.002)
        fobj = _link_obj(col, "StormDrain_Frame", frame_m, mats["dark_iron"])
        fobj.location = (2.45, -0.20, config.Z_ASPHALT_BASE + 0.005)
        bar_m = _make_box_mesh("StormDrainBar", (0.018, 0.31, 0.016), bevel=0.001)
        for k in range(11):
            bobj = _link_obj(col, f"StormDrain_Bar_{k}", bar_m, mats["dark_iron"])
            bobj.location = (2.18 + k * 0.054, -0.20, config.Z_ASPHALT_BASE + 0.007)

    # -----------------------------------------------------------------------
    # Layer 4: Sidewalk Concrete Paving (+0.1500m) + Yellow Tactile Guide Strip
    # -----------------------------------------------------------------------
    sw_mesh = _build_sidewalk_mesh("Layer4_SidewalkPaving", config.Z_SIDEWALK_BASE, 0.0)
    sw_obj = _link_obj(col, "Layer4_SidewalkPaving", sw_mesh, mats["sidewalk_pavers"])
    sw_obj["ground_layer"] = 4
    sw_obj["elevation_m"] = config.Z_SIDEWALK_BASE

    # Yellow tactile guide tiles (盲道砖, 0.30m wide, +4mm above sidewalk along curb)
    if frustum.query_box("TactileStrip_Front", (1.3, 0.55, 0.14), (14.5, 0.88, 0.16)):
        tm = _make_box_mesh("TactileFront_Mesh", (12.6, 0.30, config.Z_TACTILE_RELIEF), bevel=0.0015)
        tobj = _link_obj(col, "Layer4_TactileStrip_Front", tm, mats["tactile_yellow"])
        tobj.location = (7.9, 0.72, config.Z_SIDEWALK_BASE + config.Z_TACTILE_RELIEF * 0.5)
        # Raised tactile rib ridges along front strip
        rib_m = _make_box_mesh("TactileRib_Mesh", (12.5, 0.025, 0.004), bevel=0.001)
        for r_i in range(4):
            robj = _link_obj(col, f"TactileRib_F_{r_i}", rib_m, mats["tactile_yellow"])
            robj.location = (7.9, 0.615 + r_i * 0.07, config.Z_SIDEWALK_BASE + config.Z_TACTILE_RELIEF + 0.0015)

    if frustum.query_box("TactileStrip_Side", (0.55, 1.3, 0.14), (0.88, 12.0, 0.16)):
        tm_s = _make_box_mesh("TactileSide_Mesh", (0.30, 10.2, config.Z_TACTILE_RELIEF), bevel=0.0015)
        tobj_s = _link_obj(col, "Layer4_TactileStrip_Side", tm_s, mats["tactile_yellow"])
        tobj_s.location = (0.72, 6.4, config.Z_SIDEWALK_BASE + config.Z_TACTILE_RELIEF * 0.5)

    # -----------------------------------------------------------------------
    # Layer 5: Sidewalk Thin Rain Puddle Sheets (+0.1515 m, +1.5mm above pavers)
    # -----------------------------------------------------------------------
    sidewalk_puddles = [
        ("SidewalkPuddle_Corner", 1.65, 1.60, 0.85, 0.65, 18.0, 91),
        ("SidewalkPuddle_FrontEntry", 6.10, 1.75, 1.10, 0.58, -10.0, 103),
        ("SidewalkPuddle_SideWall", 1.55, 5.20, 0.65, 1.05, 6.0, 117),
    ]
    for pname, cx, cy, rx, ry, rot_d, seed in sidewalk_puddles:
        if frustum.query_box(pname, (cx - rx, cy - ry, 0.14), (cx + rx, cy + ry, 0.16)):
            pm = _make_puddle_disc(
                f"Layer5_{pname}", cx, cy, rx, ry, config.Z_SIDEWALK_PUDDLE, math.radians(rot_d), seed
            )
            pobj = _link_obj(col, f"Layer5_{pname}", pm, mats["puddle_water"])
            pobj["ground_layer"] = 5
            pobj["elevation_m"] = config.Z_SIDEWALK_PUDDLE

    # Opposite corner far curb & sidewalk silhouette (for continuity inside frame)
    if frustum.query_box("OppositeSidewalk_Left", (-14.0, 0.0, 0.0), (-5.0, 16.0, 0.2)):
        opp_m = _make_box_mesh("OppSidewalkLeft_Mesh", (9.0, 16.0, ch), bevel=0.01)
        opp_o = _link_obj(col, "OppSidewalk_Left", opp_m, mats["sidewalk_pavers"])
        opp_o.location = (-9.5, 8.0, ch * 0.5)

    return col
