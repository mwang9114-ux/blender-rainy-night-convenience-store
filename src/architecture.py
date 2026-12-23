"""
Real-world architectural construction for the Rainy Night Convenience Store corner building
and frustum-gated street context.

Structural & Architectural Principles:
- Authentic RC Column-Beam-Slab load-bearing grid (columns at all bay intersections,
  continuous floor slabs & perimeter spandrel beams).
- Distinct facade stratification: tall ground-floor commercial storefront (honed stone,
  granite plinth, cantilevered canopy, 12mm true refractive glass) vs upper residential
  floors (240x60mm ceramic tiles, smaller uniform openings, concrete belt courses).
- Strict horizontal sill/head alignment per floor and vertical window alignment across
  floors 2 and 3, with recessed wall reveals, thick projecting sills, casings (窗套),
  sliding frames, true 8mm glass, and recessed interior room depth.
- Functional roof (NOT a flat slab): parapet wall (女儿墙), coping cap (压顶), stairwell
  penthouse, elevated stainless water tank, HVAC exhaust vents, rainwater hopper & full
  exterior PVC downspout with pipe clamps.
- Frustum-first discipline: non-visible rear facades skip trim/openings elaboration.
"""

import math
from typing import Dict, List, Tuple

import bmesh
import bpy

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
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=min(bevel, min(size) * 0.25),
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    if mat is not None:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _cylinder(
    col: bpy.types.Collection,
    name: str,
    center: Tuple[float, float, float],
    radius: float,
    depth: float,
    mat: bpy.types.Material,
    segments: int = 20,
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    for f in bm.faces:
        f.smooth = True
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot_euler
    if mat is not None:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _build_wall_with_window_opening(
    col: bpy.types.Collection,
    prefix: str,
    axis: str,
    fixed_coord: float,
    span_start: float,
    span_end: float,
    z_floor: float,
    floor_h: float,
    win_w: float,
    win_h: float,
    sill_rel: float,
    wall_t: float,
    mats: Dict[str, bpy.types.Material],
    has_dim_interior_light: bool = False,
    has_ac_unit: bool = False,
) -> Tuple[List[bpy.types.Object], Tuple[float, float, float]]:
    """
    Build a structurally recessed masonry wall bay with a true window opening,
    projecting concrete sill (窗台), perimeter casing (窗套), sliding aluminum frame,
    real 8mm glass pane, recessed room interior box + curtains, and optional AC unit.

    axis == 'FRONT': exterior face at Y = fixed_coord, spans X in [span_start, span_end], interior is +Y
    axis == 'SIDE':  exterior face at X = fixed_coord, spans Y in [span_start, span_end], interior is +X
    """
    objs: List[bpy.types.Object] = []
    span_mid = 0.5 * (span_start + span_end)
    w_s0 = span_mid - win_w * 0.5
    w_s1 = span_mid + win_w * 0.5
    z_sill = z_floor + sill_rel
    z_head = z_sill + win_h
    z_top = z_floor + floor_h

    def _wall_piece(tag, s0, s1, z0, z1, mat, depth_off=0.0, thick=wall_t, bev=0.004):
        if s1 - s0 <= 0.01 or z1 - z0 <= 0.01:
            return None
        sm = 0.5 * (s0 + s1)
        zm = 0.5 * (z0 + z1)
        sl = s1 - s0
        zl = z1 - z0
        if axis == "FRONT":
            c = (sm, fixed_coord + thick * 0.5 + depth_off, zm)
            sz = (sl, thick, zl)
        else:
            c = (fixed_coord + thick * 0.5 + depth_off, sm, zm)
            sz = (thick, sl, zl)
        o = _box(col, f"{prefix}_{tag}", c, sz, mat, bevel=bev)
        objs.append(o)
        return o

    # 1. Masonry infill wall around the true window void (spandrel below, lintel above, left & right piers)
    _wall_piece("WallBelow", span_start, span_end, z_floor, z_sill, mats["residential_tiles"])
    _wall_piece("WallAbove", span_start, span_end, z_head, z_top, mats["residential_tiles"])
    _wall_piece("WallLeft", span_start, w_s0, z_sill, z_head, mats["residential_tiles"])
    _wall_piece("WallRight", w_s1, span_end, z_sill, z_head, mats["residential_tiles"])

    # 2. Projecting concrete window sill (窗台, real thickness 80mm, projects 75mm outward)
    sill_w = win_w + 2.0 * config.RES_WIN_CASING_WIDTH + 0.06
    _wall_piece(
        "WindowSill",
        span_mid - sill_w * 0.5,
        span_mid + sill_w * 0.5,
        z_sill - config.RES_WIN_SILL_THICK,
        z_sill + 0.005,
        mats["concrete_trim"],
        depth_off=-config.RES_WIN_SILL_PROJ,
        thick=wall_t + config.RES_WIN_SILL_PROJ + 0.02,
        bev=0.008,
    )

    # 3. Perimeter concrete window casings (窗套: head lintel trim + left/right jamb trims)
    cw = config.RES_WIN_CASING_WIDTH
    cp = config.RES_WIN_CASING_PROJ
    _wall_piece(
        "CasingTop",
        w_s0 - cw,
        w_s1 + cw,
        z_head,
        z_head + cw,
        mats["concrete_trim"],
        depth_off=-cp,
        thick=cp + 0.06,
        bev=0.006,
    )
    _wall_piece(
        "CasingLeft",
        w_s0 - cw,
        w_s0,
        z_sill,
        z_head,
        mats["concrete_trim"],
        depth_off=-cp,
        thick=cp + 0.06,
        bev=0.006,
    )
    _wall_piece(
        "CasingRight",
        w_s1,
        w_s1 + cw,
        z_sill,
        z_head,
        mats["concrete_trim"],
        depth_off=-cp,
        thick=cp + 0.06,
        bev=0.006,
    )

    # 4. Recessed aluminum sliding window frame (recessed +0.09m inside wall reveal)
    recess = 0.09
    f_t = 0.055
    f_d = 0.065
    _wall_piece("FrameBot", w_s0, w_s1, z_sill, z_sill + f_t, mats["anodized_alu"], depth_off=recess, thick=f_d, bev=0.002)
    _wall_piece("FrameTop", w_s0, w_s1, z_head - f_t, z_head, mats["anodized_alu"], depth_off=recess, thick=f_d, bev=0.002)
    _wall_piece("FrameLeft", w_s0, w_s0 + f_t, z_sill, z_head, mats["anodized_alu"], depth_off=recess, thick=f_d, bev=0.002)
    _wall_piece("FrameRight", w_s1 - f_t, w_s1, z_sill, z_head, mats["anodized_alu"], depth_off=recess, thick=f_d, bev=0.002)
    # Central vertical sliding sash mullion + upper transom bar
    _wall_piece("MullionMid", span_mid - 0.022, span_mid + 0.022, z_sill + f_t, z_head - f_t, mats["anodized_alu"], depth_off=recess, thick=f_d * 0.85, bev=0.002)
    _wall_piece("TransomBar", w_s0 + f_t, w_s1 - f_t, z_head - 0.42, z_head - 0.38, mats["anodized_alu"], depth_off=recess, thick=f_d * 0.8, bev=0.002)

    # 5. TRUE 8mm SOLID ARCHITECTURAL GLASS PANE (refractive + reflective, never opaque!)
    glass_obj = _wall_piece(
        "GlassPane",
        w_s0 + f_t * 0.7,
        w_s1 - f_t * 0.7,
        z_sill + f_t * 0.7,
        z_head - f_t * 0.7,
        mats["residential_glass"],
        depth_off=recess + 0.028,
        thick=config.RES_GLASS_THICKNESS,
        bev=0.0,
    )
    if glass_obj is not None:
        glass_obj["is_window_glass"] = True
        glass_obj["window_floor_z"] = round(z_floor, 3)
        glass_obj["window_sill_z"] = round(z_sill, 3)
        glass_obj["window_head_z"] = round(z_head, 3)

    # 6. Recessed interior residential room box + fabric curtains behind glass
    room_d = 1.65
    # Back wall, ceiling, floor, and side walls of room cavity
    _wall_piece("RoomBack", w_s0 - 0.25, w_s1 + 0.25, z_floor + 0.10, z_top - 0.10, mats["res_room_wall"], depth_off=wall_t + room_d, thick=0.08, bev=0.0)
    _wall_piece("RoomLeft", w_s0 - 0.25, w_s0 - 0.17, z_floor + 0.10, z_top - 0.10, mats["res_room_wall"], depth_off=wall_t, thick=room_d, bev=0.0)
    _wall_piece("RoomRight", w_s1 + 0.17, w_s1 + 0.25, z_floor + 0.10, z_top - 0.10, mats["res_room_wall"], depth_off=wall_t, thick=room_d, bev=0.0)
    # Partially drawn curtain on left & right interior edges
    _wall_piece("CurtainL", w_s0 + 0.02, w_s0 + 0.42, z_sill + 0.04, z_head - 0.04, mats["res_curtain"], depth_off=wall_t + 0.12, thick=0.03, bev=0.002)
    _wall_piece("CurtainR", w_s1 - 0.36, w_s1 - 0.02, z_sill + 0.04, z_head - 0.04, mats["res_curtain"], depth_off=wall_t + 0.12, thick=0.03, bev=0.002)

    # Compute interior room light coordinate (deeply recessed +0.95m inside room)
    if axis == "FRONT":
        room_light_pos = (span_mid, fixed_coord + wall_t + 0.95, z_sill + win_h * 0.62)
    else:
        room_light_pos = (fixed_coord + wall_t + 0.95, span_mid, z_sill + win_h * 0.62)

    # 7. Optional outdoor AC condenser unit mounted on steel L-brackets beside/below sill
    if has_ac_unit:
        ac_s = w_s1 + 0.42 if (span_end - w_s1) > 0.72 else w_s0 - 0.42
        ac_z = z_sill - 0.46
        ac_w, ac_d, ac_h = 0.76, 0.30, 0.54
        if axis == "FRONT":
            ac_c = (ac_s, fixed_coord - ac_d * 0.5 - 0.04, ac_z)
            ac_sz = (ac_w, ac_d, ac_h)
            br_l = (ac_s - 0.28, fixed_coord - ac_d * 0.5 - 0.02, ac_z - ac_h * 0.5 - 0.025)
            br_r = (ac_s + 0.28, fixed_coord - ac_d * 0.5 - 0.02, ac_z - ac_h * 0.5 - 0.025)
            br_sz = (0.04, ac_d + 0.06, 0.04)
            fan_c = (ac_s - 0.12, fixed_coord - ac_d - 0.045, ac_z)
            fan_rot = (math.pi * 0.5, 0.0, 0.0)
        else:
            ac_c = (fixed_coord - ac_d * 0.5 - 0.04, ac_s, ac_z)
            ac_sz = (ac_d, ac_w, ac_h)
            br_l = (fixed_coord - ac_d * 0.5 - 0.02, ac_s - 0.28, ac_z - ac_h * 0.5 - 0.025)
            br_r = (fixed_coord - ac_d * 0.5 - 0.02, ac_s + 0.28, ac_z - ac_h * 0.5 - 0.025)
            br_sz = (ac_d + 0.06, 0.04, 0.04)
            fan_c = (fixed_coord - ac_d - 0.045, ac_s - 0.12, ac_z)
            fan_rot = (0.0, math.pi * 0.5, 0.0)
        _box(col, f"{prefix}_AC_Unit", ac_c, ac_sz, mats["concrete_trim"], bevel=0.01)
        _box(col, f"{prefix}_AC_BracketL", br_l, br_sz, mats["dark_iron"], bevel=0.002)
        _box(col, f"{prefix}_AC_BracketR", br_r, br_sz, mats["dark_iron"], bevel=0.002)
        _cylinder(col, f"{prefix}_AC_FanGrille", fan_c, 0.19, 0.02, mats["dark_iron"], segments=18, rot_euler=fan_rot)

    return objs, (room_light_pos if has_dim_interior_light else None)


def build_architecture(
    scene: bpy.types.Scene, mats: Dict[str, bpy.types.Material], frustum
) -> Tuple[bpy.types.Collection, List[Tuple[str, Tuple[float, float, float]]]]:
    """
    Build the corner mixed-use convenience store building + frustum-gated neighbors.
    Returns (collection, list of (name, pos) for faint residential interior window lights).
    """
    col = bpy.data.collections.new("Architecture")
    scene.collection.children.link(col)
    res_light_sockets: List[Tuple[str, Tuple[float, float, float]]] = []

    x0, y0 = config.BLDG_X0, config.BLDG_Y0
    x1, y1 = config.BLDG_X1, config.BLDG_Y1
    bw_x = config.BAY_WIDTHS_X
    bd_y = config.BAY_DEPTHS_Y

    # Structural grid lines
    grid_x = [x0]
    for w in bw_x:
        grid_x.append(grid_x[-1] + w)
    grid_y = [y0]
    for d in bd_y:
        grid_y.append(grid_y[-1] + d)

    cs = config.COL_SIZE
    h_total = config.Z_ROOF_SLAB - config.Z_F1_FLOOR

    # -----------------------------------------------------------------------
    # 1. STRUCTURAL FRAME: Load-bearing RC Columns, Floor Slabs & Spandrel Beams
    # -----------------------------------------------------------------------
    for ix, gx in enumerate(grid_x):
        for iy, gy in enumerate(grid_y):
            # Only exterior perimeter + interior visible columns
            cx = gx + (cs * 0.5 if ix == 0 else (-cs * 0.5 if ix == len(grid_x) - 1 else 0.0))
            cy = gy + (cs * 0.5 if iy == 0 else (-cs * 0.5 if iy == len(grid_y) - 1 else 0.0))
            if not frustum.query_box(f"StructCol_{ix}_{iy}", (cx - cs, cy - cs, config.Z_F1_FLOOR), (cx + cs, cy + cs, config.Z_ROOF_SLAB)):
                continue
            # Ground-floor commercial stone-clad column
            _box(
                col,
                f"StructCol_F1_{ix}_{iy}",
                (cx, cy, config.Z_F1_FLOOR + config.FLOOR_1_HEIGHT * 0.5),
                (cs + 0.03, cs + 0.03, config.FLOOR_1_HEIGHT),
                mats["commercial_stone"],
                bevel=0.008,
            )
            # Granite plinth base wrap (勒脚) around exterior columns
            if ix == 0 or iy == 0:
                _box(
                    col,
                    f"ColPlinth_{ix}_{iy}",
                    (cx, cy, config.Z_F1_FLOOR + config.PLINTH_HEIGHT * 0.5),
                    (cs + 0.03 + 2.0 * config.PLINTH_PROJECTION, cs + 0.03 + 2.0 * config.PLINTH_PROJECTION, config.PLINTH_HEIGHT),
                    mats["plinth_granite"],
                    bevel=0.008,
                )
            # Upper floors continuous concrete pilaster column
            upper_h = config.Z_ROOF_SLAB - config.Z_F2_FLOOR
            _box(
                col,
                f"StructCol_Upper_{ix}_{iy}",
                (cx, cy, config.Z_F2_FLOOR + upper_h * 0.5),
                (cs, cs, upper_h),
                mats["concrete_trim"],
                bevel=0.006,
            )

    # Continuous Floor Slabs & Perimeter Belt Courses (檐口/腰线) at F2, F3, Roof
    for name_tag, z_slab in [
        ("F2_Slab", config.Z_F2_FLOOR),
        ("F3_Slab", config.Z_F3_FLOOR),
        ("Roof_Slab", config.Z_ROOF_SLAB),
    ]:
        # Structural concrete floor slab spanning full footprint
        _box(
            col,
            f"Struct_{name_tag}",
            (0.5 * (x0 + x1), 0.5 * (y0 + y1), z_slab - config.SLAB_THICKNESS * 0.5),
            (x1 - x0, y1 - y0, config.SLAB_THICKNESS),
            mats["concrete_trim"],
            bevel=0.004,
        )
        # Perimeter spandrel beam & exterior drip belt course (檐口/腰线) on visible Front & Side
        _box(
            col,
            f"BeltCourse_Front_{name_tag}",
            (0.5 * (x0 + x1), y0 - 0.04, z_slab - 0.08),
            ((x1 - x0) + 0.14, 0.16, 0.20),
            mats["concrete_trim"],
            bevel=0.008,
        )
        _box(
            col,
            f"BeltCourse_Side_{name_tag}",
            (x0 - 0.04, 0.5 * (y0 + y1), z_slab - 0.08),
            (0.16, (y1 - y0) + 0.14, 0.20),
            mats["concrete_trim"],
            bevel=0.008,
        )

    # -----------------------------------------------------------------------
    # 2. GROUND FLOOR COMMERCIAL STOREFRONT (Tall scale, true 12mm glass!)
    # -----------------------------------------------------------------------
    z_g0 = config.Z_F1_FLOOR
    z_g_top = z_g0 + config.STORE_GLASS_TOP_REL
    z_g_ceiling = config.Z_F2_FLOOR - config.SLAB_THICKNESS
    st_recess = 0.08

    # Front facade (Y = y0): 3 bays -> Bay 0 (Window), Bay 1 (Sliding Glass Entrance), Bay 2 (Window)
    for b_idx in range(len(bw_x)):
        bx0 = grid_x[b_idx] + (cs if b_idx == 0 else cs * 0.5)
        bx1 = grid_x[b_idx + 1] - (cs if b_idx == len(bw_x) - 1 else cs * 0.5)
        bmid = 0.5 * (bx0 + bx1)
        bw = bx1 - bx0

        # Upper spandrel beam above storefront glass
        _box(
            col,
            f"F1_FrontSpandrel_{b_idx}",
            (bmid, y0 + 0.14, 0.5 * (z_g_top + z_g_ceiling)),
            (bw + 0.04, 0.28, z_g_ceiling - z_g_top),
            mats["commercial_stone"],
            bevel=0.006,
        )

        if b_idx == 1:
            # CENTER BAY: Automatic Double Sliding Glass Entrance Door
            door_w = 2.05
            side_l = (bw - door_w) * 0.5
            # Stepped granite entry threshold (+4cm store floor elevation)
            _box(col, "Entry_Threshold", (bmid, y0 + 0.16, z_g0 + 0.02), (door_w + 0.10, 0.36, 0.04), mats["plinth_granite"], bevel=0.006)
            # Aluminum header housing (automatic sliding door motor box)
            _box(col, "Entry_AutoHeader", (bmid, y0 + st_recess + 0.04, z_g_top - 0.10), (bw, 0.16, 0.20), mats["anodized_alu"], bevel=0.004)
            # Vertical door jamb mullions
            for dx in (bx0 + 0.03, bmid - door_w * 0.5, bmid + door_w * 0.5, bx1 - 0.03):
                _box(col, f"Entry_Jamb_{dx:.2f}", (dx, y0 + st_recess + 0.04, 0.5 * (z_g0 + z_g_top)), (0.06, 0.10, z_g_top - z_g0), mats["anodized_alu"], bevel=0.002)
            # Sliding door panels (slightly ajar? closed with crisp vertical chrome handles & bottom kickplates)
            for s_idx, sx0, sx1 in [(0, bmid - door_w * 0.5 + 0.03, bmid - 0.01), (1, bmid + 0.01, bmid + door_w * 0.5 - 0.03)]:
                sm = 0.5 * (sx0 + sx1)
                sw = sx1 - sx0
                # Aluminum kickplate + top rail
                _box(col, f"DoorKick_{s_idx}", (sm, y0 + st_recess + 0.04, z_g0 + 0.12), (sw, 0.045, 0.16), mats["anodized_alu"], bevel=0.002)
                _box(col, f"DoorTopRail_{s_idx}", (sm, y0 + st_recess + 0.04, z_g_top - 0.24), (sw, 0.045, 0.06), mats["anodized_alu"], bevel=0.002)
                # TRUE 12mm Door Glass Pane
                g = _box(
                    col,
                    f"StorefrontGlass_Door_{s_idx}",
                    (sm, y0 + st_recess + 0.04, 0.5 * (z_g0 + 0.20 + z_g_top - 0.27)),
                    (sw - 0.04, config.STORE_GLASS_THICKNESS, (z_g_top - 0.27) - (z_g0 + 0.20)),
                    mats["storefront_glass"],
                    bevel=0.0,
                )
                g["is_window_glass"] = True
                # Stainless vertical pull handle
                hx = bmid - 0.12 if s_idx == 0 else bmid + 0.12
                _cylinder(col, f"DoorHandle_{s_idx}", (hx, y0 + st_recess - 0.01, z_g0 + 1.15), 0.014, 0.55, mats["galv_steel"])

            # Flanking sidelite glass panels left & right of entrance
            for side_tag, sx0, sx1 in [("L", bx0 + 0.06, bmid - door_w * 0.5 - 0.03), ("R", bmid + door_w * 0.5 + 0.03, bx1 - 0.06)]:
                if sx1 - sx0 > 0.10:
                    sm = 0.5 * (sx0 + sx1)
                    _box(col, f"SideliteBase_{side_tag}", (sm, y0 + 0.10, z_g0 + 0.26), (sx1 - sx0, 0.22, 0.52), mats["plinth_granite"], bevel=0.005)
                    g = _box(
                        col,
                        f"StorefrontGlass_Sidelite_{side_tag}",
                        (sm, y0 + st_recess + 0.04, 0.5 * (z_g0 + 0.52 + z_g_top - 0.20)),
                        (sx1 - sx0, config.STORE_GLASS_THICKNESS, (z_g_top - 0.20) - (z_g0 + 0.52)),
                        mats["storefront_glass"],
                        bevel=0.0,
                    )
                    g["is_window_glass"] = True
        else:
            # BAY 0 & BAY 2: Wide Storefront Display Windows (low granite plinth 0.52m + tall 12mm true glass!)
            _box(
                col,
                f"F1_FrontPlinth_{b_idx}",
                (bmid, y0 + 0.11, z_g0 + config.PLINTH_HEIGHT * 0.5),
                (bw + 0.02, 0.26, config.PLINTH_HEIGHT),
                mats["plinth_granite"],
                bevel=0.006,
            )
            # Top & bottom aluminum glazing channels + mid vertical mullion
            _box(col, f"F1_FrontFrameBot_{b_idx}", (bmid, y0 + st_recess + 0.04, z_g0 + config.PLINTH_HEIGHT + 0.03), (bw, 0.09, 0.06), mats["anodized_alu"], bevel=0.002)
            _box(col, f"F1_FrontFrameTop_{b_idx}", (bmid, y0 + st_recess + 0.04, z_g_top - 0.03), (bw, 0.09, 0.06), mats["anodized_alu"], bevel=0.002)
            _box(col, f"F1_FrontMullion_{b_idx}", (bmid, y0 + st_recess + 0.04, 0.5 * (z_g0 + config.PLINTH_HEIGHT + z_g_top)), (0.055, 0.09, z_g_top - (z_g0 + config.PLINTH_HEIGHT)), mats["anodized_alu"], bevel=0.002)
            # Left & right TRUE 12mm display glass panes
            for sub_i, gx0, gx1 in [(0, bx0 + 0.02, bmid - 0.028), (1, bmid + 0.028, bx1 - 0.02)]:
                g = _box(
                    col,
                    f"StorefrontGlass_Front_{b_idx}_{sub_i}",
                    (0.5 * (gx0 + gx1), y0 + st_recess + 0.04, 0.5 * (z_g0 + config.PLINTH_HEIGHT + 0.06 + z_g_top - 0.06)),
                    (gx1 - gx0, config.STORE_GLASS_THICKNESS, (z_g_top - 0.06) - (z_g0 + config.PLINTH_HEIGHT + 0.06)),
                    mats["storefront_glass"],
                    bevel=0.0,
                )
                g["is_window_glass"] = True

    # Side Facade Ground Floor (X = x0): Bay 0 = Side Display Window, Bay 1 = Solid Masonry Poster Wall
    for b_idx in range(len(bd_y)):
        by0 = grid_y[b_idx] + (cs if b_idx == 0 else cs * 0.5)
        by1 = grid_y[b_idx + 1] - (cs if b_idx == len(bd_y) - 1 else cs * 0.5)
        bmid = 0.5 * (by0 + by1)
        bd = by1 - by0
        if b_idx == 0:
            # Side Storefront Window looking right into the store's left aisle & magazine rack!
            _box(col, "F1_SidePlinth_0", (x0 + 0.11, bmid, z_g0 + config.PLINTH_HEIGHT * 0.5), (0.26, bd + 0.02, config.PLINTH_HEIGHT), mats["plinth_granite"], bevel=0.006)
            _box(col, "F1_SideSpandrel_0", (x0 + 0.14, bmid, 0.5 * (z_g_top + z_g_ceiling)), (0.28, bd + 0.04, z_g_ceiling - z_g_top), mats["commercial_stone"], bevel=0.006)
            _box(col, "F1_SideFrameBot_0", (x0 + st_recess + 0.04, bmid, z_g0 + config.PLINTH_HEIGHT + 0.03), (0.09, bd, 0.06), mats["anodized_alu"], bevel=0.002)
            _box(col, "F1_SideFrameTop_0", (x0 + st_recess + 0.04, bmid, z_g_top - 0.03), (0.09, bd, 0.06), mats["anodized_alu"], bevel=0.002)
            _box(col, "F1_SideMullion_0", (x0 + st_recess + 0.04, bmid, 0.5 * (z_g0 + config.PLINTH_HEIGHT + z_g_top)), (0.09, 0.055, z_g_top - (z_g0 + config.PLINTH_HEIGHT)), mats["anodized_alu"], bevel=0.002)
            for sub_i, gy0, gy1 in [(0, by0 + 0.02, bmid - 0.028), (1, bmid + 0.028, by1 - 0.02)]:
                g = _box(
                    col,
                    f"StorefrontGlass_Side_0_{sub_i}",
                    (x0 + st_recess + 0.04, 0.5 * (gy0 + gy1), 0.5 * (z_g0 + config.PLINTH_HEIGHT + 0.06 + z_g_top - 0.06)),
                    (config.STORE_GLASS_THICKNESS, gy1 - gy0, (z_g_top - 0.06) - (z_g0 + config.PLINTH_HEIGHT + 0.06)),
                    mats["storefront_glass"],
                    bevel=0.0,
                )
                g["is_window_glass"] = True
        else:
            # Side Bay 1: Solid commercial stone wall with granite plinth (勒脚) -> hosts layered aged posters!
            _box(col, "F1_SidePlinth_1", (x0 - config.PLINTH_PROJECTION * 0.5 + 0.12, bmid, z_g0 + config.PLINTH_HEIGHT * 0.5), (0.24 + config.PLINTH_PROJECTION, bd + 0.04, config.PLINTH_HEIGHT), mats["plinth_granite"], bevel=0.006)
            wall_obj = _box(
                col,
                "F1_SideSolidWall_1",
                (x0 + 0.12, bmid, 0.5 * (z_g0 + config.PLINTH_HEIGHT + z_g_ceiling)),
                (0.24, bd + 0.04, z_g_ceiling - (z_g0 + config.PLINTH_HEIGHT)),
                mats["commercial_stone"],
                bevel=0.004,
            )
            wall_obj["poster_host_wall"] = "SIDE_X"
            wall_obj["wall_exterior_coord"] = x0

    # Rear & Right Ground-Floor Structural Enclosure Walls (no exterior trim since culled from frustum!)
    _box(col, "F1_BackWall_North", (0.5 * (x0 + x1), y1 - 0.12, 0.5 * (z_g0 + z_g_ceiling)), (x1 - x0, 0.24, z_g_ceiling - z_g0), mats["store_wall"], bevel=0.0)
    _box(col, "F1_RightWall_East", (x1 - 0.12, 0.5 * (y0 + y1), 0.5 * (z_g0 + z_g_ceiling)), (0.24, y1 - y0, z_g_ceiling - z_g0), mats["store_wall"], bevel=0.0)

    # -----------------------------------------------------------------------
    # 3. CANTILEVERED STOREFRONT CANOPY / SIGN CORNICE (檐口雨棚)
    # -----------------------------------------------------------------------
    cz = config.CANOPY_Z
    cd = config.CANOPY_DEPTH
    ch = config.CANOPY_HEIGHT
    # Wraps front facade and wraps around side Bay 0 to corner
    _box(
        col,
        "Canopy_FrontBody",
        (0.5 * (x0 + x1) - 0.20, y0 - cd * 0.5, cz + ch * 0.5),
        ((x1 - x0) + 0.45, cd, ch),
        mats["anodized_alu"],
        bevel=0.01,
    )
    _box(
        col,
        "Canopy_SideWrap",
        (x0 - cd * 0.42, y0 + bd_y[0] * 0.5, cz + ch * 0.5),
        (cd * 0.84, bd_y[0] + 0.30, ch),
        mats["anodized_alu"],
        bevel=0.01,
    )
    # Sloped top rain flashing cap on canopy
    _box(
        col,
        "Canopy_TopCapFront",
        (0.5 * (x0 + x1) - 0.20, y0 - cd * 0.5, cz + ch + 0.03),
        ((x1 - x0) + 0.52, cd + 0.08, 0.06),
        mats["galv_steel"],
        bevel=0.005,
    )
    # Steel cantilever diagonal brackets underneath canopy soffit
    for gx in grid_x:
        _box(col, f"CanopyBracket_{gx:.1f}", (gx, y0 - cd * 0.45, cz - 0.06), (0.06, cd * 0.82, 0.08), mats["dark_iron"], bevel=0.003)

    # -----------------------------------------------------------------------
    # 4. UPPER RESIDENTIAL FLOORS (2F & 3F — Uniform Window Heights, Vertically Aligned!)
    # -----------------------------------------------------------------------
    # Only a couple of windows get a subtle deeply-recessed warm lamp (like forgotten lights)
    dim_lit_windows = {("FRONT", 2, 0), ("SIDE", 3, 0)}
    ac_windows = {("FRONT", 2, 2), ("FRONT", 3, 1), ("SIDE", 2, 1)}

    for floor_num, z_fl, fl_h in [
        (2, config.Z_F2_FLOOR, config.FLOOR_2_HEIGHT),
        (3, config.Z_F3_FLOOR, config.FLOOR_3_HEIGHT),
    ]:
        # Front Facade (3 strictly vertically aligned bays!)
        for b_idx in range(len(bw_x)):
            bx0 = grid_x[b_idx] + (cs if b_idx == 0 else cs * 0.5)
            bx1 = grid_x[b_idx + 1] - (cs if b_idx == len(bw_x) - 1 else cs * 0.5)
            if frustum.query_box(f"ResWin_Front_F{floor_num}_B{b_idx}", (bx0, y0 - 0.2, z_fl), (bx1, y0 + 0.5, z_fl + fl_h)):
                _, lpos = _build_wall_with_window_opening(
                    col,
                    f"F{floor_num}_FrontBay{b_idx}",
                    "FRONT",
                    y0,
                    bx0,
                    bx1,
                    z_fl,
                    fl_h,
                    config.RES_WIN_WIDTH,
                    config.RES_WIN_HEIGHT,
                    config.RES_WIN_SILL_REL,
                    config.EXT_WALL_THICKNESS,
                    mats,
                    has_dim_interior_light=(("FRONT", floor_num, b_idx) in dim_lit_windows),
                    has_ac_unit=(("FRONT", floor_num, b_idx) in ac_windows),
                )
                if lpos:
                    res_light_sockets.append((f"ResLight_Front_F{floor_num}_B{b_idx}", lpos))

        # Side Facade (2 strictly vertically aligned bays!)
        for b_idx in range(len(bd_y)):
            by0 = grid_y[b_idx] + (cs if b_idx == 0 else cs * 0.5)
            by1 = grid_y[b_idx + 1] - (cs if b_idx == len(bd_y) - 1 else cs * 0.5)
            if frustum.query_box(f"ResWin_Side_F{floor_num}_B{b_idx}", (x0 - 0.2, by0, z_fl), (x0 + 0.5, by1, z_fl + fl_h)):
                _, lpos = _build_wall_with_window_opening(
                    col,
                    f"F{floor_num}_SideBay{b_idx}",
                    "SIDE",
                    x0,
                    by0,
                    by1,
                    z_fl,
                    fl_h,
                    config.RES_WIN_WIDTH,
                    config.RES_WIN_HEIGHT,
                    config.RES_WIN_SILL_REL,
                    config.EXT_WALL_THICKNESS,
                    mats,
                    has_dim_interior_light=(("SIDE", floor_num, b_idx) in dim_lit_windows),
                    has_ac_unit=(("SIDE", floor_num, b_idx) in ac_windows),
                )
                if lpos:
                    res_light_sockets.append((f"ResLight_Side_F{floor_num}_B{b_idx}", lpos))

        # Back (+Y) & East (+X) walls: Frustum + backface check — strictly culled from architectural detail!
        if frustum.query_box(
            f"RearNorthFacadeDetail_F{floor_num}",
            (x0, y1 - 0.3, z_fl),
            (x1, y1 + 0.1, z_fl + fl_h),
            include_wet_reflection=False,
            outward_normal=(0.0, 1.0, 0.0),
        ):
            # Only elaborate if ever visible (skipped when culled)
            pass
        if frustum.query_box(
            f"RearEastFacadeDetail_F{floor_num}",
            (x1 - 0.3, y0, z_fl),
            (x1 + 0.1, y1, z_fl + fl_h),
            include_wet_reflection=False,
            outward_normal=(1.0, 0.0, 0.0),
        ):
            pass
        # Simple watertight structural back blockers only (zero trim/windows/AC invested)
        _box(col, f"BackBlockerOnly_F{floor_num}", (0.5 * (x0 + x1), y1 - 0.12, z_fl + fl_h * 0.5), (x1 - x0, 0.24, fl_h), mats["concrete_trim"], bevel=0.0)
        _box(col, f"EastBlockerOnly_F{floor_num}", (x1 - 0.12, 0.5 * (y0 + y1), z_fl + fl_h * 0.5), (0.24, y1 - y0, fl_h), mats["concrete_trim"], bevel=0.0)

    # -----------------------------------------------------------------------
    # 5. ROOF ARCHITECTURE: Parapet (女儿墙), Coping (压顶), Penthouse, Water Tank, HVAC, Drainage
    # -----------------------------------------------------------------------
    zr = config.Z_ROOF_SLAB
    ph = config.PARAPET_HEIGHT
    pt = config.PARAPET_THICKNESS
    co = config.COPING_OVERHANG
    ch_cap = config.COPING_HEIGHT

    # Waterproof roof membrane surface
    _box(col, "Roof_WaterproofMembrane", (0.5 * (x0 + x1), 0.5 * (y0 + y1), zr + 0.02), (x1 - x0 - 0.2, y1 - y0 - 0.2, 0.04), mats["roof_membrane"], bevel=0.0)

    # 4 Parapet Walls + Projecting Concrete Coping Caps (女儿墙 + 压顶)
    parapets = [
        ("Parapet_Front", (0.5 * (x0 + x1), y0 + pt * 0.5, zr + ph * 0.5), (x1 - x0, pt, ph)),
        ("Parapet_Back",  (0.5 * (x0 + x1), y1 - pt * 0.5, zr + ph * 0.5), (x1 - x0, pt, ph)),
        ("Parapet_Side",  (x0 + pt * 0.5, 0.5 * (y0 + y1), zr + ph * 0.5), (pt, y1 - y0, ph)),
        ("Parapet_East",  (x1 - pt * 0.5, 0.5 * (y0 + y1), zr + ph * 0.5), (pt, y1 - y0, ph)),
    ]
    for pname, pc, psz in parapets:
        _box(col, pname, pc, psz, mats["concrete_trim"], bevel=0.006)
        cap_sz = (psz[0] + 2 * co, psz[1] + 2 * co, ch_cap)
        _box(col, pname + "_Coping", (pc[0], pc[1], zr + ph + ch_cap * 0.5), cap_sz, mats["concrete_trim"], bevel=0.008)

    # Roof Stairwell Penthouse (出屋面楼梯间) positioned toward visible front-left roof silhouette
    if frustum.query_box("Roof_Penthouse", (x0 + 0.8, y0 + 1.4, zr), (x0 + 4.4, y0 + 4.6, zr + 3.0)):
        _box(col, "Roof_Penthouse_Body", (x0 + 2.5, y0 + 2.8, zr + 1.42), (3.2, 2.6, 2.84), mats["concrete_trim"], bevel=0.01)
        _box(col, "Roof_Penthouse_RoofOverhang", (x0 + 2.5, y0 + 2.8, zr + 2.90), (3.55, 2.95, 0.14), mats["concrete_trim"], bevel=0.01)
        _box(col, "Roof_Penthouse_Door", (x0 + 2.1, y0 + 1.48, zr + 1.05), (0.95, 0.06, 2.00), mats["dark_iron"], bevel=0.004)

    # Elevated Stainless Steel Roof Water Tank (屋顶水箱) clearly silhouetted from street corner!
    if frustum.query_box("Roof_WaterTank", (x0 + 4.8, y0 + 0.8, zr), (x0 + 7.8, y0 + 3.6, zr + 3.4)):
        tx, ty = x0 + 6.1, y0 + 1.85
        # Steel quad leg stand raising tank cleanly above 1.05m parapet
        for lx in (-0.62, 0.62):
            for ly in (-0.62, 0.62):
                _box(col, f"WaterTankLeg_{lx:.1f}_{ly:.1f}", (tx + lx, ty + ly, zr + 0.72), (0.08, 0.08, 1.44), mats["dark_iron"], bevel=0.002)
        _box(col, "WaterTankFrame", (tx, ty, zr + 1.42), (1.52, 1.52, 0.08), mats["dark_iron"], bevel=0.003)
        # Cylindrical stainless tank + top cap + feed pipe
        _cylinder(col, "Roof_WaterTank_Body", (tx, ty, zr + 2.28), 0.76, 1.66, mats["galv_steel"], segments=24)
        _cylinder(col, "Roof_WaterTank_Lid", (tx, ty, zr + 3.16), 0.80, 0.12, mats["galv_steel"], segments=24)
        _cylinder(col, "Roof_WaterTank_Pipe", (tx - 0.86, ty - 0.30, zr + 1.30), 0.045, 2.40, mats["galv_steel"], segments=12)

    # Roof HVAC Chiller & Exhaust Vents (排风帽) near front parapet
    if frustum.query_box("Roof_HVAC", (x0 + 1.0, y0 + 0.6, zr), (x0 + 10.5, y0 + 2.5, zr + 2.5)):
        _box(col, "Roof_HVAC_Chiller", (x0 + 9.2, y0 + 1.5, zr + 0.95), (1.55, 0.95, 1.85), mats["galv_steel"], bevel=0.01)
        _cylinder(col, "Roof_VentPipe_1", (x0 + 4.4, y0 + 1.1, zr + 1.15), 0.16, 2.25, mats["galv_steel"], segments=16)
        _cylinder(col, "Roof_VentCap_1", (x0 + 4.4, y0 + 1.1, zr + 2.32), 0.30, 0.10, mats["galv_steel"], segments=16)
        _cylinder(col, "Roof_VentPipe_2", (x0 + 8.0, y0 + 1.1, zr + 1.05), 0.13, 2.05, mats["galv_steel"], segments=16)
        _cylinder(col, "Roof_VentCap_2", (x0 + 8.0, y0 + 1.1, zr + 2.12), 0.24, 0.09, mats["galv_steel"], segments=16)

    # -----------------------------------------------------------------------
    # 6. ROOF DRAINAGE HOPPER & FULL-HEIGHT EXTERIOR DOWNSPOUT (落水管)
    # -----------------------------------------------------------------------
    dp_x = x0 - 0.075
    dp_y = y0 + 4.02
    _box(col, "Drain_RoofHopper", (dp_x, dp_y, zr + 0.12), (0.24, 0.28, 0.26), mats["galv_steel"], bevel=0.005)
    _cylinder(
        col,
        "Drain_Downspout_Main",
        (dp_x, dp_y, 0.5 * (config.Z_F1_FLOOR + 0.20 + zr + 0.05)),
        0.052,
        (zr + 0.05) - (config.Z_F1_FLOOR + 0.20),
        mats["pvc_pipe"],
        segments=16,
    )
    _cylinder(
        col,
        "Drain_DischargeElbow",
        (dp_x - 0.09, dp_y, config.Z_F1_FLOOR + 0.18),
        0.052,
        0.24,
        mats["pvc_pipe"],
        segments=14,
        rot_euler=(0.0, math.radians(65.0), 0.0),
    )
    z_cl = config.Z_F1_FLOOR + 0.90
    idx_cl = 0
    while z_cl < zr:
        _box(col, f"Drain_Clamp_{idx_cl}", (dp_x + 0.035, dp_y, z_cl), (0.14, 0.13, 0.035), mats["dark_iron"], bevel=0.002)
        z_cl += 1.40
        idx_cl += 1

    # -----------------------------------------------------------------------
    # 7. FRUSTUM-GATED NEIGHBORING & DISTANT CONTEXT BUILDINGS (City Block Continuity)
    # -----------------------------------------------------------------------
    # Adjacent left-back neighbor building continuing along Side Street (Y: 11.2 -> 21.0)
    if frustum.query_box("Neighbor_NorthBlock", (x0, y1, 0.15), (x1, y1 + 10.0, 12.5)):
        _box(col, "Neighbor_North_Body", (0.5 * (x0 + x1), y1 + 4.8, 0.15 + 6.1), (x1 - x0 - 0.1, 9.6, 12.2), mats["neighbor_stucco"], bevel=0.01)
        _box(col, "Neighbor_North_Parapet", (0.5 * (x0 + x1), y1 + 4.8, 12.65), (x1 - x0, 9.7, 0.75), mats["concrete_trim"], bevel=0.01)
        for fl_z in (4.15, 7.05, 9.95):
            for wy in (y1 + 2.0, y1 + 5.2, y1 + 8.0):
                _box(col, f"NeighborN_WinFrame_{fl_z:.1f}_{wy:.1f}", (x0 + 0.03, wy, fl_z + 1.5), (0.10, 1.35, 1.42), mats["anodized_alu"], bevel=0.003)
                g = _box(col, f"NeighborN_WinGlass_{fl_z:.1f}_{wy:.1f}", (x0 + 0.05, wy, fl_z + 1.5), (0.01, 1.25, 1.32), mats["residential_glass"], bevel=0.0)
                g["is_window_glass"] = True

    # Adjacent right-hand building continuing along Front Street (X: 14.0 -> 26.0)
    if frustum.query_box("Neighbor_EastBlock", (x1, y0, 0.15), (x1 + 12.0, y1, 11.5)):
        _box(col, "Neighbor_East_Body", (x1 + 6.0, 0.5 * (y0 + y1), 0.15 + 5.0), (12.0, y1 - y0, 10.0), mats["neighbor_stucco"], bevel=0.01)
        _box(col, "Neighbor_East_Parapet", (x1 + 6.0, 0.5 * (y0 + y1), 10.5), (12.1, y1 - y0 + 0.1, 0.70), mats["concrete_trim"], bevel=0.01)

    # Distant dark street-block silhouettes enclosing left, back, and right horizons (NO floating island!)
    if frustum.query_box("Distant_WestBlock", (-18.0, 3.0, 0.15), (-6.2, 24.0, 15.0)):
        _box(col, "Distant_West_Body", (-11.5, 13.5, 7.2), (10.5, 20.5, 14.2), mats["distant_facade"], bevel=0.01)
        _box(col, "Distant_West_Parapet", (-11.5, 13.5, 14.7), (10.7, 20.7, 0.85), mats["concrete_trim"], bevel=0.01)
        for idx_w, (wy, wz) in enumerate([(7.5, 5.4), (11.0, 5.4), (7.5, 8.5), (11.0, 8.5)]):
            _box(col, f"DistantWin_Frame_{idx_w}", (-6.32, wy, wz), (0.14, 1.30, 1.40), mats["anodized_alu"], bevel=0.002)
            _box(col, f"DistantWin_Room_{idx_w}", (-6.85, wy, wz), (0.95, 1.24, 1.34), mats["res_room_wall"], bevel=0.0)
            g = _box(col, f"DistantWin_Glass_{idx_w}", (-6.30, wy, wz), (0.01, 1.20, 1.30), mats["residential_glass"], bevel=0.0)
            g["is_window_glass"] = True
            if idx_w == 2:
                res_light_sockets.append(("Distant_ForgottenLight", (-6.75, wy, wz + 0.15)))

    # Far misty skyline blocks along North Side Street & East Front Street (strictly dark, non-emissive)
    if frustum.query_box("Distant_NorthSkyline", (-16.0, 22.0, 0.0), (16.0, 42.0, 18.0)):
        _box(col, "Distant_NorthBlock_R", (9.0, 29.0, 8.5), (12.0, 12.0, 17.0), mats["distant_facade"], bevel=0.0)
        _box(col, "Distant_NorthBlock_L", (-10.0, 31.0, 7.0), (12.0, 12.0, 14.0), mats["distant_facade"], bevel=0.0)
    if frustum.query_box("Distant_EastSkyline", (26.0, 2.5, 0.0), (42.0, 18.0, 16.0)):
        _box(col, "Distant_EastBlock_1", (32.5, 8.5, 6.8), (12.0, 11.0, 13.6), mats["distant_facade"], bevel=0.0)
        _box(col, "Distant_EastBlock_2", (36.0, -9.0, 5.5), (10.0, 8.0, 11.0), mats["distant_facade"], bevel=0.0)
    if frustum.query_box("Distant_FarLeftBlock", (-32.0, -2.0, 0.0), (-16.0, 18.0, 14.0)):
        _box(col, "Distant_FarLeft_Body", (-24.0, 8.0, 6.0), (14.0, 18.0, 12.0), mats["distant_facade"], bevel=0.0)

    return col, res_light_sockets
