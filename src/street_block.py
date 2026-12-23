"""
Full cohesive urban street-block architecture and municipal street furniture so
the convenience store sits naturally inside a real living neighborhood corner
instead of an isolated building surrounded by blank boxes.

Includes:
- East adjacent mixed-use block: 2 closed ground-floor neighborhood shops
  (hardware store & pharmacy with corrugated metal roll-up shutters, weathered
  fascia signs, awnings) + upper residential floors with aligned windows, sills,
  security grilles, AC units, and roof parapet/tank.
- North adjacent side-street block: closed barbershop with roll-up shutter,
  weathered red/gold sign, awning, stools + upper residential windows & balconies.
- Opposite-corner West block: commercial arcade columns, closed shutters, upper
  aligned recessed windows, belt courses, and parapet.
- Municipal street infrastructure: intersection traffic signal gantry (red/green
  lenses casting subtle crimson wet-road reflection!), concrete utility poles
  with cross-arms, insulators & catenary overhead cables spanning the intersection,
  granite sidewalk tree pits with street trees, steel corner bollards/guardrails,
  municipal trash bin, cast-iron road manhole covers.
- Storefront & alley life props: parked electric delivery scooter under side-wall
  shelter, storefront welcome mat, umbrella stand with wet umbrellas, and curb-side
  outdoor drink vending machine.
"""

import math
import random
from typing import Dict, List, Tuple

import bmesh
import bpy
from mathutils import Vector

import config


def _box(
    col: bpy.types.Collection,
    name: str,
    center: Tuple[float, float, float],
    size: Tuple[float, float, float],
    mat: bpy.types.Material,
    bevel: float = 0.005,
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(size) * 0.2), segments=1, affect="EDGES", clamp_overlap=True)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    if mat:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _cyl(
    col: bpy.types.Collection,
    name: str,
    center: Tuple[float, float, float],
    r1: float,
    r2: float,
    depth: float,
    mat: bpy.types.Material,
    segs: int = 14,
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    for f in bm.faces:
        f.smooth = True
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    if mat:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _uv_quad(
    col: bpy.types.Collection,
    name: str,
    corners: Tuple[Tuple[float, float, float], ...],
    mat: bpy.types.Material,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    vs = [bm.verts.new(c) for c in corners]
    f = bm.faces.new(vs)
    f.loops[0][uv].uv = (0.0, 0.0)
    f.loops[1][uv].uv = (1.0, 0.0)
    f.loops[2][uv].uv = (1.0, 1.0)
    f.loops[3][uv].uv = (0.0, 1.0)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _build_shutter(
    col: bpy.types.Collection,
    name: str,
    axis: str,
    face_coord: float,
    span_center: float,
    width: float,
    z0: float,
    z1: float,
    mats: Dict[str, bpy.types.Material],
) -> None:
    """Build a realistic corrugated metal roll-up security shutter (卷帘门) + top roll housing."""
    h = z1 - z0
    # Top roll housing box
    if axis == "FRONT":
        _box(col, f"{name}_RollBox", (span_center, face_coord - 0.08, z1 + 0.14), (width + 0.10, 0.24, 0.28), mats["galv_steel"], bevel=0.005)
        _box(col, f"{name}_BackPlate", (span_center, face_coord + 0.04, z0 + h * 0.5), (width, 0.06, h), mats["shutter_metal"], bevel=0.002)
        # Side guide rails
        for sx in (span_center - width * 0.5, span_center + width * 0.5):
            _box(col, f"{name}_Rail_{sx:.1f}", (sx, face_coord + 0.01, z0 + h * 0.5), (0.07, 0.09, h), mats["dark_iron"], bevel=0.002)
        # Horizontal corrugated ribs every 14cm
        bm = bmesh.new()
        z = z0 + 0.08
        while z < z1 - 0.05:
            ret = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(width - 0.06, 0.025, 0.045), verts=ret["verts"])
            bmesh.ops.translate(bm, vec=(span_center, face_coord + 0.005, z), verts=ret["verts"])
            z += 0.14
    else:
        _box(col, f"{name}_RollBox", (face_coord - 0.08, span_center, z1 + 0.14), (0.24, width + 0.10, 0.28), mats["galv_steel"], bevel=0.005)
        _box(col, f"{name}_BackPlate", (face_coord + 0.04, span_center, z0 + h * 0.5), (0.06, width, h), mats["shutter_metal"], bevel=0.002)
        for sy in (span_center - width * 0.5, span_center + width * 0.5):
            _box(col, f"{name}_Rail_{sy:.1f}", (face_coord + 0.01, sy, z0 + h * 0.5), (0.09, 0.07, h), mats["dark_iron"], bevel=0.002)
        bm = bmesh.new()
        z = z0 + 0.08
        while z < z1 - 0.05:
            ret = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(0.025, width - 0.06, 0.045), verts=ret["verts"])
            bmesh.ops.translate(bm, vec=(face_coord + 0.005, span_center, z), verts=ret["verts"])
            z += 0.14

    m = bpy.data.meshes.new(name + "_SlatsMesh")
    bm.normal_update()
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name + "_Slats", m)
    o.data.materials.append(mats["shutter_metal"])
    col.objects.link(o)


def _add_facade_window_cluster(
    col: bpy.types.Collection,
    prefix: str,
    axis: str,
    face_coord: float,
    outward_sign: float,
    centers: List[float],
    floor_zs: List[float],
    mats: Dict[str, bpy.types.Material],
) -> None:
    """Add real architectural window frames, projecting sills, true glass & dark room depth on neighbor buildings."""
    for f_i, z_fl in enumerate(floor_zs):
        z_sill = z_fl + 0.90
        w_w, w_h = 1.38, 1.42
        for c_i, sc in enumerate(centers):
            tag = f"{prefix}_F{f_i}_W{c_i}"
            if axis == "FRONT":
                # Dark recessed backing cavity + sill + casing + frame + true glass
                _box(col, f"{tag}_Cav", (sc, face_coord - outward_sign * 0.04, z_sill + w_h * 0.5), (w_w, 0.06, w_h), mats["res_room_wall"], bevel=0.0)
                _box(col, f"{tag}_Sill", (sc, face_coord + outward_sign * 0.05, z_sill - 0.04), (w_w + 0.22, 0.14, 0.08), mats["concrete_trim"], bevel=0.005)
                _box(col, f"{tag}_Head", (sc, face_coord + outward_sign * 0.025, z_sill + w_h + 0.045), (w_w + 0.18, 0.08, 0.09), mats["concrete_trim"], bevel=0.004)
                _box(col, f"{tag}_Mid", (sc, face_coord + outward_sign * 0.005, z_sill + w_h * 0.5), (0.05, 0.06, w_h), mats["anodized_alu"], bevel=0.002)
                g = _box(col, f"{tag}_Glass", (sc, face_coord + outward_sign * 0.002, z_sill + w_h * 0.5), (w_w - 0.06, 0.008, w_h - 0.06), mats["residential_glass"], bevel=0.0)
                g["is_window_glass"] = True
            else:
                _box(col, f"{tag}_Cav", (face_coord - outward_sign * 0.04, sc, z_sill + w_h * 0.5), (0.06, w_w, w_h), mats["res_room_wall"], bevel=0.0)
                _box(col, f"{tag}_Sill", (face_coord + outward_sign * 0.05, sc, z_sill - 0.04), (0.14, w_w + 0.22, 0.08), mats["concrete_trim"], bevel=0.005)
                _box(col, f"{tag}_Head", (face_coord + outward_sign * 0.025, sc, z_sill + w_h + 0.045), (0.08, w_w + 0.18, 0.09), mats["concrete_trim"], bevel=0.004)
                _box(col, f"{tag}_Mid", (face_coord + outward_sign * 0.005, sc, z_sill + w_h * 0.5), (0.06, 0.05, w_h), mats["anodized_alu"], bevel=0.002)
                g = _box(col, f"{tag}_Glass", (face_coord + outward_sign * 0.002, sc, z_sill + w_h * 0.5), (0.008, w_w - 0.06, w_h - 0.06), mats["residential_glass"], bevel=0.0)
                g["is_window_glass"] = True


def _build_catenary_cable(
    col: bpy.types.Collection,
    name: str,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    sag: float,
    radius: float,
    mat: bpy.types.Material,
    steps: int = 16,
) -> None:
    """Build a realistic sagging overhead power/telecom cable between two poles."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    pts = []
    for i in range(steps + 1):
        t = i / float(steps)
        p = v0.lerp(v1, t)
        p.z -= 4.0 * sag * t * (1.0 - t)
        pts.append(p)

    bm = bmesh.new()
    segs = 6
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[i + 1] - pts[i - 1]).normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
        u = tang.cross(up).normalized()
        v = tang.cross(u).normalized()
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            ring.append(bm.verts.new(p + (u * math.cos(a) + v * math.sin(a)) * radius))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
            f.smooth = True

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)


def _build_street_tree(
    col: bpy.types.Collection,
    name: str,
    base_xy: Tuple[float, float],
    z_ground: float,
    mats: Dict[str, bpy.types.Material],
    seed: int = 1,
) -> None:
    """Build a granite sidewalk tree pit + dark wet street tree trunk, forked branches & sparse foliage."""
    bx, by = base_xy
    rng = random.Random(seed)
    # Granite tree pit border (1.25m x 1.25m) + soil bed
    _box(col, f"{name}_PitSoil", (bx, by, z_ground + 0.01), (1.15, 1.15, 0.02), mats["wet_asphalt"], bevel=0.0)
    for dx, dy, sx, sy in [
        (0.0, -0.60, 1.32, 0.12), (0.0, 0.60, 1.32, 0.12),
        (-0.60, 0.0, 0.12, 1.08), (0.60, 0.0, 0.12, 1.08),
    ]:
        _box(col, f"{name}_Curb_{dx:.1f}_{dy:.1f}", (bx + dx, by + dy, z_ground + 0.04), (sx, sy, 0.08), mats["granite_curb"], bevel=0.006)

    # Trunk
    trunk_h = 2.85
    _cyl(col, f"{name}_Trunk", (bx, by, z_ground + trunk_h * 0.5), 0.15, 0.10, trunk_h, mats["tree_bark"], segs=10)

    # 5 primary forked branches + sparse wet foliage clusters
    bm_fol = bmesh.new()
    for i in range(5):
        ang = i * (2.0 * math.pi / 5.0) + rng.uniform(-0.25, 0.25)
        tilt = rng.uniform(0.45, 0.72)
        blen = rng.uniform(1.65, 2.35)
        bdir = Vector((math.cos(ang) * math.sin(tilt), math.sin(ang) * math.sin(tilt), math.cos(tilt)))
        p0 = Vector((bx, by, z_ground + trunk_h - 0.15))
        p1 = p0 + bdir * blen
        pmid = 0.5 * (p0 + p1)
        bm_b = bmesh.new()
        bmesh.ops.create_cone(bm_b, cap_ends=True, cap_tris=False, segments=7, radius1=0.065, radius2=0.025, depth=blen)
        m_b = bpy.data.meshes.new(f"{name}_Branch_{i}")
        bm_b.to_mesh(m_b)
        bm_b.free()
        bo = bpy.data.objects.new(f"{name}_Branch_{i}", m_b)
        bo.location = pmid
        bo.rotation_mode = "QUATERNION"
        bo.rotation_quaternion = bdir.to_track_quat("Z", "Y")
        bo.data.materials.append(mats["tree_bark"])
        col.objects.link(bo)

        # Organic leaf clusters around branch tips (smooth-shaded)
        for k in range(6):
            c_pos = p1 + Vector((rng.uniform(-0.75, 0.75), rng.uniform(-0.75, 0.75), rng.uniform(-0.30, 0.60)))
            rad = rng.uniform(0.24, 0.46)
            ret = bmesh.ops.create_icosphere(bm_fol, subdivisions=2, radius=rad)
            for v in ret["verts"]:
                v.co.x *= rng.uniform(0.85, 1.30)
                v.co.y *= rng.uniform(0.85, 1.30)
                v.co.z *= rng.uniform(0.55, 0.90)
                v.co += c_pos
    for f in bm_fol.faces:
        f.smooth = True

    m_f = bpy.data.meshes.new(name + "_FoliageMesh")
    bm_fol.normal_update()
    bm_fol.to_mesh(m_f)
    bm_fol.free()
    fo = bpy.data.objects.new(name + "_Foliage", m_f)
    fo.data.materials.append(mats["tree_foliage"])
    col.objects.link(fo)


def _build_delivery_scooter(
    col: bpy.types.Collection,
    name: str,
    pos: Tuple[float, float, float],
    yaw_deg: float,
    mats: Dict[str, bpy.types.Material],
) -> None:
    """Build a realistic parked Chinese electric delivery scooter (外卖电动车) under side shelter."""
    parent = bpy.data.objects.new(name, None)
    parent.location = pos
    parent.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
    col.objects.link(parent)

    def _pbox(tag, c, sz, mat, rot=(0.0, 0.0, 0.0)):
        o = _box(col, f"{name}_{tag}", c, sz, mat, bevel=0.01, rot_euler=rot)
        o.parent = parent
        return o

    def _pcyl(tag, c, r, d, mat, rot=(0.0, 0.0, 0.0)):
        o = _cyl(col, f"{name}_{tag}", c, r, r, d, mat, segs=16, rot_euler=rot)
        o.parent = parent
        return o

    # Front & rear rubber tires
    _pcyl("WheelFront", (0.0, -0.58, 0.24), 0.24, 0.11, mats["pos_dark"], rot=(0.0, math.pi * 0.5, 0.0))
    _pcyl("WheelRear",  (0.0,  0.58, 0.24), 0.24, 0.11, mats["pos_dark"], rot=(0.0, math.pi * 0.5, 0.0))
    # Footboard, front leg shield & rear body shell
    _pbox("Footboard", (0.0, 0.02, 0.28), (0.38, 0.88, 0.10), mats["dark_iron"])
    _pbox("FrontShield", (0.0, -0.44, 0.66), (0.40, 0.18, 0.72), mats["scooter_body"], rot=(math.radians(14.0), 0.0, 0.0))
    _pbox("RearBody", (0.0, 0.42, 0.52), (0.36, 0.58, 0.28), mats["scooter_body"])
    _pbox("Seat", (0.0, 0.34, 0.72), (0.32, 0.54, 0.11), mats["pos_dark"])
    # Handlebar + steering stem
    _pcyl("Handlebar", (0.0, -0.48, 1.00), 0.018, 0.66, mats["galv_steel"], rot=(0.0, math.pi * 0.5, 0.0))
    # Iconic yellow insulated delivery box (外卖保温箱) on rear rack!
    _pbox("DeliveryBox", (0.0, 0.68, 0.94), (0.46, 0.44, 0.44), mats["tactile_yellow"])
    # Dim red rear taillight reflector
    _pbox("TailReflector", (0.0, 0.74, 0.56), (0.14, 0.03, 0.06), mats["traffic_red"])


def build_street_block_and_props(
    scene: bpy.types.Scene,
    mats: Dict[str, bpy.types.Material],
    frustum,
) -> Tuple[bpy.types.Collection, List[Tuple[str, Tuple[float, float, float], Tuple[float, float, float], float]]]:
    """
    Build realistic neighboring street-block buildings, closed shops, traffic signal,
    overhead utility poles & cables, street trees, bollards, scooter & storefront props.

    Returns (collection, list of (name, pos, rgb_color, watts) for extra street-block accent lights).
    """
    col = bpy.data.collections.new("Urban_Street_Block")
    scene.collection.children.link(col)
    accent_lights: List[Tuple[str, Tuple[float, float, float], Tuple[float, float, float], float]] = []

    x0, y0 = config.BLDG_X0, config.BLDG_Y0
    x1, y1 = config.BLDG_X1, config.BLDG_Y1
    zsw = config.Z_SIDEWALK_BASE

    # -----------------------------------------------------------------------
    # 1. EAST ADJACENT MIXED-USE BUILDING (Right of Convenience Store: X = 14.0..26.0)
    #    Ground floor: 2 closed neighborhood shops with roll-up shutters + aged signs!
    #    Upper floors: 2F/3F aligned residential windows, sills, belt courses & parapet!
    # -----------------------------------------------------------------------
    ex0, ex1 = x1, x1 + 12.0
    _box(col, "EastBlock_Body", (0.5 * (ex0 + ex1), 0.5 * (y0 + y1), zsw + 5.10), (ex1 - ex0, y1 - y0, 10.20), mats["neighbor_warm_stucco"], bevel=0.01)
    _box(col, "EastBlock_Parapet", (0.5 * (ex0 + ex1), 0.5 * (y0 + y1), zsw + 10.60), (ex1 - ex0 + 0.1, y1 - y0 + 0.1, 0.85), mats["concrete_trim"], bevel=0.01)
    # Horizontal floor belt courses aligning structurally with our convenience store!
    for zb in (config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB):
        _box(col, f"EastBlock_Belt_{zb:.1f}", (0.5 * (ex0 + ex1), y0 - 0.04, zb - 0.08), (ex1 - ex0 + 0.08, 0.16, 0.20), mats["concrete_trim"], bevel=0.006)
    # Ground-floor commercial stone pilasters separating the 2 neighbor shops
    for px in (ex0 + 0.25, ex0 + 6.0, ex1 - 0.25):
        _box(col, f"EastShop_Col_{px:.1f}", (px, y0 + 0.10, zsw + 1.90), (0.46, 0.36, 3.80), mats["commercial_stone"], bevel=0.006)
    # Shop 1: 老周五金建材 (closed metal shutter + weathered dark blue fascia sign)
    _build_shutter(col, "EastShop1_HardwareShutter", "FRONT", y0, ex0 + 3.12, 5.10, zsw, zsw + 2.85, mats)
    _box(col, "EastShop1_SignBox", (ex0 + 3.12, y0 - 0.18, config.CANOPY_Z + 0.30), (5.55, 0.34, 0.74), mats["dark_iron"], bevel=0.006)
    _uv_quad(
        col, "EastShop1_SignFace",
        ((ex0 + 0.42, y0 - 0.36, config.CANOPY_Z - 0.02), (ex0 + 5.82, y0 - 0.36, config.CANOPY_Z - 0.02),
         (ex0 + 5.82, y0 - 0.36, config.CANOPY_Z + 0.62), (ex0 + 0.42, y0 - 0.36, config.CANOPY_Z + 0.62)),
        mats["sign_neighbor_hardware"],
    )
    # Shop 2: 康民大药房 (closed metal shutter + faint green night-duty sign glow!)
    _build_shutter(col, "EastShop2_PharmacyShutter", "FRONT", y0, ex0 + 8.88, 5.10, zsw, zsw + 2.85, mats)
    _box(col, "EastShop2_SignBox", (ex0 + 8.88, y0 - 0.18, config.CANOPY_Z + 0.30), (5.55, 0.34, 0.74), mats["dark_iron"], bevel=0.006)
    _uv_quad(
        col, "EastShop2_SignFace",
        ((ex0 + 6.18, y0 - 0.36, config.CANOPY_Z - 0.02), (ex0 + 11.58, y0 - 0.36, config.CANOPY_Z - 0.02),
         (ex0 + 11.58, y0 - 0.36, config.CANOPY_Z + 0.62), (ex0 + 6.18, y0 - 0.36, config.CANOPY_Z + 0.62)),
        mats["sign_neighbor_pharmacy"],
    )
    # Upper residential windows on East Block (aligned with main building!)
    _add_facade_window_cluster(
        col, "EastBlockWin", "FRONT", y0, -1.0,
        [ex0 + 2.1, ex0 + 5.8, ex0 + 9.6],
        [config.Z_F2_FLOOR, config.Z_F3_FLOOR],
        mats,
    )

    # -----------------------------------------------------------------------
    # 2. NORTH ADJACENT MIXED-USE BUILDING (Left along Side Street: Y = 11.2..22.0)
    #    Ground floor: Closed barbershop with roll-up shutter, red/gold sign & awning!
    # -----------------------------------------------------------------------
    ny0, ny1 = y1, y1 + 10.8
    _box(col, "NorthBlock_Body", (0.5 * (x0 + x1), 0.5 * (ny0 + ny1), zsw + 6.10), (x1 - x0 - 0.08, ny1 - ny0, 12.20), mats["neighbor_stucco"], bevel=0.01)
    _box(col, "NorthBlock_Parapet", (0.5 * (x0 + x1), 0.5 * (ny0 + ny1), zsw + 12.60), (x1 - x0, ny1 - ny0 + 0.1, 0.85), mats["concrete_trim"], bevel=0.01)
    for zb in (config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB):
        _box(col, f"NorthBlock_Belt_{zb:.1f}", (x0 - 0.04, 0.5 * (ny0 + ny1), zb - 0.08), (0.16, ny1 - ny0 + 0.08, 0.20), mats["concrete_trim"], bevel=0.006)
    # Closed barbershop roll-up shutter & weathered fascia sign facing -X
    _build_shutter(col, "NorthShop_BarberShutter", "SIDE", x0, ny0 + 3.4, 4.40, zsw, zsw + 2.80, mats)
    _box(col, "NorthShop_SignBox", (x0 - 0.18, ny0 + 3.4, config.CANOPY_Z + 0.25), (0.34, 4.85, 0.72), mats["dark_iron"], bevel=0.006)
    _uv_quad(
        col, "NorthShop_SignFace",
        ((x0 - 0.36, ny0 + 5.75, config.CANOPY_Z - 0.06), (x0 - 0.36, ny0 + 1.05, config.CANOPY_Z - 0.06),
         (x0 - 0.36, ny0 + 1.05, config.CANOPY_Z + 0.56), (x0 - 0.36, ny0 + 5.75, config.CANOPY_Z + 0.56)),
        mats["sign_neighbor_barber"],
    )
    _add_facade_window_cluster(
        col, "NorthBlockWin", "SIDE", x0, -1.0,
        [ny0 + 2.2, ny0 + 5.6, ny0 + 8.8],
        [config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB],
        mats,
    )

    # -----------------------------------------------------------------------
    # 3. OPPOSITE-CORNER WEST BUILDING (Across Side Street: X = -17.0..-6.2, Y = 2.8..23.0)
    #    Detailed commercial arcade + closed shutters + aligned residential windows!
    # -----------------------------------------------------------------------
    wx_face = -6.20
    _box(col, "WestBlock_Body", (-11.6, 12.9, zsw + 6.9), (10.8, 20.2, 13.8), mats["distant_facade"], bevel=0.01)
    _box(col, "WestBlock_Parapet", (-11.6, 12.9, zsw + 14.2), (11.0, 20.4, 0.90), mats["concrete_trim"], bevel=0.01)
    for zb in (config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB):
        _box(col, f"WestBlock_Belt_{zb:.1f}", (wx_face + 0.04, 12.9, zb - 0.08), (0.16, 20.3, 0.22), mats["concrete_trim"], bevel=0.006)
        _box(col, f"WestBlock_BeltFront_{zb:.1f}", (-11.6, 2.76, zb - 0.08), (10.9, 0.16, 0.22), mats["concrete_trim"], bevel=0.006)
    # Ground-floor closed shutters along West block facing +X (into side street) and -Y
    _build_shutter(col, "WestShop_FrontShutter", "FRONT", 2.80, -8.8, 4.2, zsw, zsw + 2.85, mats)
    _add_facade_window_cluster(
        col, "WestBlockWin_East", "SIDE", wx_face, +1.0,
        [5.2, 8.8, 12.4, 16.0],
        [config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB],
        mats,
    )
    _add_facade_window_cluster(
        col, "WestBlockWin_South", "FRONT", 2.80, -1.0,
        [-8.0, -11.4, -14.8],
        [config.Z_F2_FLOOR, config.Z_F3_FLOOR, config.Z_ROOF_SLAB],
        mats,
    )

    # Distant background urban street canyon blocks (dark misty skyline, zero glowing windows)
    _box(col, "Skyline_NorthFar_R", (10.0, 31.0, 8.8), (14.0, 12.0, 17.6), mats["distant_facade"], bevel=0.0)
    _box(col, "Skyline_NorthFar_L", (-11.0, 32.0, 7.6), (14.0, 12.0, 15.2), mats["distant_facade"], bevel=0.0)
    _box(col, "Skyline_EastFar", (33.0, 9.5, 7.2), (12.0, 13.0, 14.4), mats["distant_facade"], bevel=0.0)
    _box(col, "Skyline_WestFar", (-25.0, 9.0, 6.2), (14.0, 18.0, 12.4), mats["distant_facade"], bevel=0.0)

    # -----------------------------------------------------------------------
    # 4. INTERSECTION TRAFFIC SIGNAL GANTRY (路口红绿灯 — casts cinematic red road glow!)
    #    Stands on opposite left corner curb (-5.4, 0.45), arm reaches out over side crosswalk
    # -----------------------------------------------------------------------
    tp_x, tp_y = -5.35, 0.55
    _cyl(col, "TrafficSignal_Pole", (tp_x, tp_y, zsw + 3.15), 0.11, 0.08, 6.30, mats["galv_steel"], segs=12)
    # Horizontal cantilever arm reaching toward +X over the intersection
    _cyl(col, "TrafficSignal_Arm", (tp_x + 2.25, tp_y, zsw + 5.75), 0.065, 0.055, 4.50, mats["galv_steel"], segs=10, rot_euler=(0.0, math.pi * 0.5, 0.0))
    # Traffic signal housing box facing the camera (-Y)
    sig_x, sig_y, sig_z = tp_x + 3.15, tp_y - 0.16, zsw + 5.65
    _box(col, "TrafficSignal_Housing", (sig_x, sig_y, sig_z), (1.05, 0.24, 0.38), mats["dark_iron"], bevel=0.01)
    # Visor hoods & 3 lenses (RED ON, amber off, green off — iconic rainy night crimson road reflection!)
    for idx_l, (lx, lmat) in enumerate([(-0.30, mats["traffic_red"]), (0.0, mats["pos_dark"]), (0.30, mats["pos_dark"])]):
        _cyl(col, f"TrafficLens_{idx_l}", (sig_x + lx, sig_y - 0.125, sig_z), 0.105, 0.105, 0.02, lmat, segs=16, rot_euler=(math.pi * 0.5, 0.0, 0.0))
        _cyl(col, f"TrafficVisor_{idx_l}", (sig_x + lx, sig_y - 0.20, sig_z + 0.03), 0.115, 0.115, 0.16, mats["dark_iron"], segs=12, rot_euler=(math.pi * 0.5, 0.0, 0.0))

    # Pedestrian crosswalk signal box on the pole at Z = 2.65m (green walk icon / red stop icon)
    _box(col, "PedSignal_Housing", (tp_x + 0.16, tp_y - 0.08, zsw + 2.65), (0.28, 0.22, 0.56), mats["dark_iron"], bevel=0.008)
    _box(col, "PedSignal_GreenLens", (tp_x + 0.16, tp_y - 0.195, zsw + 2.52), (0.18, 0.02, 0.18), mats["traffic_green"], bevel=0.0)
    # Local subtle red traffic-signal spill light (paints wet puddles with realistic red reflection!)
    accent_lights.append(("Light_TrafficSignal_RedSpill", (sig_x, sig_y - 0.35, sig_z - 0.15), (1.0, 0.12, 0.08), 38.0))
    accent_lights.append(("Light_PedSignal_GreenSpill", (tp_x + 0.16, tp_y - 0.32, zsw + 2.52), (0.12, 1.0, 0.42), 10.0))

    # -----------------------------------------------------------------------
    # 5. CONCRETE UTILITY POLES & OVERHEAD SAGGING POWER CABLES (水泥电线杆与架空线)
    # -----------------------------------------------------------------------
    poles = [
        ("UtilityPole_CornerLeft", (-5.45, 7.60), 8.6),
        ("UtilityPole_SideBack",   (0.42, 14.50), 8.6),
        ("UtilityPole_FrontEast",  (16.80, 0.45), 8.6),
    ]
    pole_tops: Dict[str, Vector] = {}
    for pname, (px, py), ph in poles:
        _cyl(col, pname, (px, py, zsw + ph * 0.5), 0.15, 0.10, ph, mats["concrete_trim"], segs=12)
        # Galvanized steel cross-arms near top
        _box(col, f"{pname}_CrossArm1", (px, py, zsw + ph - 0.55), (1.35, 0.08, 0.08), mats["galv_steel"], bevel=0.002)
        _box(col, f"{pname}_CrossArm2", (px, py, zsw + ph - 1.15), (1.15, 0.08, 0.08), mats["galv_steel"], bevel=0.002)
        pole_tops[pname] = Vector((px, py, zsw + ph - 0.55))

    # Sagging overhead cable bundles spanning across the street corner & along the facade!
    p_left = pole_tops["UtilityPole_CornerLeft"]
    p_back = pole_tops["UtilityPole_SideBack"]
    p_east = pole_tops["UtilityPole_FrontEast"]
    bldg_anchor_side = Vector((x0 - 0.05, y0 + 1.2, config.Z_F3_FLOOR + 1.65))
    bldg_anchor_front = Vector((x1 - 0.4, y0 - 0.05, config.Z_F3_FLOOR + 1.65))

    cable_spans = [
        (p_left + Vector((-0.45, 0, 0)), p_back + Vector((-0.45, 0, 0)), 0.55),
        (p_left + Vector((0.0, 0, -0.60)), p_back + Vector((0.0, 0, -0.60)), 0.68),
        (p_left + Vector((0.45, 0, 0)), bldg_anchor_side, 0.48),
        (p_left + Vector((0.45, 0, -0.58)), bldg_anchor_side + Vector((0, 0, -0.45)), 0.60),
        (bldg_anchor_front, p_east + Vector((-0.35, 0, 0)), 0.42),
        (bldg_anchor_front + Vector((0, 0, -0.45)), p_east + Vector((-0.35, 0, -0.58)), 0.52),
        (p_left + Vector((0.35, 0, -0.25)), p_east + Vector((-0.45, 0, -0.25)), 1.25),  # Dramatic diagonal cross-street wire!
    ]
    for idx_c, (c0, c1, sag) in enumerate(cable_spans):
        _build_catenary_cable(col, f"OverheadCable_{idx_c}", tuple(c0), tuple(c1), sag, 0.012, mats["dark_iron"])

    # -----------------------------------------------------------------------
    # 6. SIDEWALK STREET TREES, BOLLARDS, TRASH BIN, MANHOLES & SCOOTER
    # -----------------------------------------------------------------------
    _build_street_tree(col, "StreetTree_East", (14.8, 1.05), zsw, mats, seed=17)
    _build_street_tree(col, "StreetTree_Side", (1.05, 11.4), zsw, mats, seed=29)

    # Stainless steel corner sidewalk anti-parking bollards (防撞柱) around the curved corner
    bollard_pts = [
        (0.45, 1.45), (0.68, 0.72), (1.45, 0.45),
        (3.20, 0.36), (5.20, 0.36), (7.20, 0.36), (9.20, 0.36),
        (0.36, 3.20), (0.36, 4.90),
    ]
    for b_i, (bx, by) in enumerate(bollard_pts):
        _cyl(col, f"CornerBollard_{b_i}", (bx, by, zsw + 0.38), 0.048, 0.045, 0.76, mats["galv_steel"], segs=12)
        # Subtle reflective safety collar band near top of bollard
        _cyl(col, f"CornerBollardBand_{b_i}", (bx, by, zsw + 0.64), 0.049, 0.049, 0.07, mats["tactile_yellow"], segs=12)

    # Municipal dual trash bin beside front-right curb
    _box(col, "StreetTrashBin_Body", (10.45, 0.95, zsw + 0.46), (0.76, 0.42, 0.92), mats["shelf_accent"], bevel=0.012)
    _box(col, "StreetTrashBin_Lid", (10.45, 0.95, zsw + 0.96), (0.80, 0.46, 0.08), mats["galv_steel"], bevel=0.008)

    # Cast-iron street manhole covers (铸铁井盖) flush on wet asphalt
    for mh_i, (mx, my) in enumerate([(1.25, -4.15), (-2.95, -1.65), (7.60, -2.80)]):
        _cyl(col, f"RoadManhole_{mh_i}", (mx, my, config.Z_ASPHALT_BASE + 0.004), 0.38, 0.38, 0.008, mats["dark_iron"], segs=20)

    # Parked electric delivery scooter (外卖电动车) sheltering beside the side poster wall!
    _build_delivery_scooter(col, "DeliveryScooter_Side", (1.82, 8.65, zsw), yaw_deg=-12.0, mats=mats)

    # Storefront entrance welcome mat, umbrella stand with folded wet umbrellas & outdoor A-frame
    door_x = config.BLDG_X0 + 3.80 + 1.90
    _box(col, "Store_WelcomeMat", (door_x, y0 - 0.42, zsw + 0.006), (1.65, 0.78, 0.012), mats["pos_dark"], bevel=0.002)
    # Umbrella stand beside left door jamb
    ux, uy = door_x - 1.25, y0 - 0.25
    _cyl(col, "UmbrellaStand_Bucket", (ux, uy, zsw + 0.26), 0.14, 0.16, 0.52, mats["galv_steel"], segs=14)
    for u_i, (udx, udy, tilt) in enumerate([(-0.04, 0.02, 0.14), (0.04, -0.03, -0.16), (0.0, 0.04, 0.10)]):
        _cyl(col, f"WetUmbrella_{u_i}", (ux + udx, uy + udy, zsw + 0.46), 0.032, 0.018, 0.78, mats["dark_iron"], segs=8, rot_euler=(tilt, tilt * 0.7, 0.0))

    # Outdoor glowing beverage vending machine tucked against the right-hand storefront wall (X = 13.5, Y = 2.42)
    vm_x, vm_y = x1 - 0.65, y0 - 0.36
    _box(col, "OutdoorVending_Cabinet", (vm_x, vm_y, zsw + 0.96), (1.05, 0.68, 1.92), mats["shelf_white"], bevel=0.01)
    _box(col, "OutdoorVending_Display", (vm_x, vm_y - 0.345, zsw + 1.18), (0.86, 0.02, 1.12), mats["vending_glow"], bevel=0.0)
    _box(col, "OutdoorVending_Pickup", (vm_x, vm_y - 0.345, zsw + 0.36), (0.78, 0.04, 0.30), mats["pos_dark"], bevel=0.004)
    accent_lights.append(("Light_VendingMachine_Spill", (vm_x, vm_y - 0.52, zsw + 1.15), (0.88, 0.95, 1.0), 18.0))

    return col, accent_lights
