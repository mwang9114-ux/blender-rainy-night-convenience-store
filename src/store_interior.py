"""
Full 3D interior modeling of the convenience store visible through the transparent
refractive storefront glass:
- 0.60m x 0.60m ceramic tiled floor + suspended acoustic ceiling grid
- 6 physical overhead fluorescent/LED tube light housings + diffusers
- 3 double-sided supermarket gondola shelving aisles with end-caps
- 4-bay glass-door wall refrigerated beverage coolers along the back wall
- L-shaped checkout counter with POS touchscreen, barcode scanner, hot oden/bun
  warmer case, coffee machine, cigarette display rack, and illuminated menu board
- Front-window magazine & drink rack
- 350+ individually placed, UV-mapped packaged goods (bottles, cans, boxes, cups)
"""

import math
import random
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
    bevel: float = 0.004,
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
    if mat:
        obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _make_uv_product_box(bm: bmesh.types.BMesh, uv_layer, center: Tuple[float, float, float], size: Tuple[float, float, float], tile_idx: int) -> None:
    """Append a packaged product box mapped to tile_idx (0..15) in the 4x4 product atlas."""
    cx, cy, cz = center
    sx, sy, sz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
    coords = [
        (cx - sx, cy - sy, cz - sz),
        (cx + sx, cy - sy, cz - sz),
        (cx + sx, cy + sy, cz - sz),
        (cx - sx, cy + sy, cz - sz),
        (cx - sx, cy - sy, cz + sz),
        (cx + sx, cy - sy, cz + sz),
        (cx + sx, cy + sy, cz + sz),
        (cx - sx, cy + sy, cz + sz),
    ]
    v = [bm.verts.new(c) for c in coords]
    faces_idx = [
        (0, 1, 5, 4),  # Front (-Y)
        (1, 2, 6, 5),  # Right (+X)
        (2, 3, 7, 6),  # Back (+Y)
        (3, 0, 4, 7),  # Left (-X)
        (4, 5, 6, 7),  # Top (+Z)
        (3, 2, 1, 0),  # Bottom (-Z)
    ]
    row, col_i = divmod(tile_idx % 16, 4)
    u0 = col_i * 0.25 + 0.01
    u1 = (col_i + 1) * 0.25 - 0.01
    # PIL row 0 is top -> V in [0.75, 1.0]
    v1 = 1.0 - row * 0.25 - 0.01
    v0 = 1.0 - (row + 1) * 0.25 + 0.01

    for fi in faces_idx:
        f = bm.faces.new([v[i] for i in fi])
        f.loops[0][uv_layer].uv = (u0, v0)
        f.loops[1][uv_layer].uv = (u1, v0)
        f.loops[2][uv_layer].uv = (u1, v1)
        f.loops[3][uv_layer].uv = (u0, v1)


def _make_uv_bottle(bm: bmesh.types.BMesh, uv_layer, center: Tuple[float, float, float], radius: float, height: float, tile_idx: int, segs: int = 8) -> None:
    """Append a low-poly real-scale bottle/can cylinder mapped to the 4x4 product atlas."""
    cx, cy, cz = center
    z0 = cz - height * 0.5
    z1 = cz + height * 0.36
    z2 = cz + height * 0.50
    r_neck = radius * 0.42

    row, col_i = divmod(tile_idx % 16, 4)
    u0 = col_i * 0.25 + 0.01
    u1 = (col_i + 1) * 0.25 - 0.01
    v1 = 1.0 - row * 0.25 - 0.01
    v0 = 1.0 - (row + 1) * 0.25 + 0.01

    ring0, ring1, ring2 = [], [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        ring0.append(bm.verts.new((cx + radius * ca, cy + radius * sa, z0)))
        ring1.append(bm.verts.new((cx + radius * ca, cy + radius * sa, z1)))
        ring2.append(bm.verts.new((cx + r_neck * ca, cy + r_neck * sa, z2)))

    for i in range(segs):
        j = (i + 1) % segs
        ua = u0 + (u1 - u0) * (i / float(segs))
        ub = u0 + (u1 - u0) * ((i + 1) / float(segs))
        f1 = bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        f1.smooth = True
        f1.loops[0][uv_layer].uv = (ua, v0)
        f1.loops[1][uv_layer].uv = (ub, v0)
        f1.loops[2][uv_layer].uv = (ub, v1)
        f1.loops[3][uv_layer].uv = (ua, v1)

        f2 = bm.faces.new((ring1[i], ring1[j], ring2[j], ring2[i]))
        f2.smooth = True
        for lp in f2.loops:
            lp[uv_layer].uv = (0.5 * (u0 + u1), v1)

    ftop = bm.faces.new(ring2)
    for lp in ftop.loops:
        lp[uv_layer].uv = (0.5 * (u0 + u1), v1)


def build_store_interior(
    scene: bpy.types.Scene, mats: Dict[str, bpy.types.Material], frustum
) -> Tuple[bpy.types.Collection, List[Tuple[str, Tuple[float, float, float]]], List[Tuple[str, Tuple[float, float, float]]]]:
    """
    Build the complete interior of the convenience store behind the glass.
    Returns (collection, ceiling_tube_positions, cooler_strip_positions).
    """
    col = bpy.data.collections.new("Store_Interior")
    scene.collection.children.link(col)

    x0 = config.BLDG_X0 + 0.25
    x1 = config.BLDG_X1 - 0.25
    y0 = config.BLDG_Y0 + 0.25
    y1 = config.BLDG_Y1 - 0.25
    zf = config.Z_STORE_INTERIOR_FLOOR  # 0.19m
    zc = zf + 3.22                      # 3.41m suspended ceiling

    # -----------------------------------------------------------------------
    # 1. INTERIOR TILED FLOOR, CEILING & PARTITION WALLS
    # -----------------------------------------------------------------------
    _box(col, "Interior_Floor", (0.5 * (x0 + x1), 0.5 * (y0 + y1), zf - 0.025), (x1 - x0, y1 - y0, 0.05), mats["store_floor"], bevel=0.0)
    _box(col, "Interior_Ceiling", (0.5 * (x0 + x1), 0.5 * (y0 + y1), zc + 0.03), (x1 - x0, y1 - y0, 0.06), mats["store_ceiling"], bevel=0.0)
    # Interior warm-white wainscot & wall panels along back & east walls
    _box(col, "Interior_BackWall", (0.5 * (x0 + x1), y1 - 0.04, 0.5 * (zf + zc)), (x1 - x0, 0.08, zc - zf), mats["store_wall"], bevel=0.0)
    _box(col, "Interior_EastWall", (x1 - 0.04, 0.5 * (y0 + y1), 0.5 * (zf + zc)), (0.08, y1 - y0, zc - zf), mats["store_wall"], bevel=0.0)

    # -----------------------------------------------------------------------
    # 2. OVERHEAD FLUORESCENT/LED TUBE FIXTURES (灯管 — 2 rows x 3 fixtures)
    # -----------------------------------------------------------------------
    tube_positions: List[Tuple[str, Tuple[float, float, float]]] = []
    tube_xs = [x0 + 1.9, x0 + 5.2, x0 + 8.5]
    tube_ys = [y0 + 1.95, y0 + 5.15]
    idx_t = 0
    for ty in tube_ys:
        for tx in tube_xs:
            # Physical recessed aluminum troffer housing + twin tube diffusers
            _box(col, f"CeilingTroffer_{idx_t}", (tx, ty, zc - 0.025), (1.32, 0.28, 0.05), mats["shelf_white"], bevel=0.002)
            # Mark front-left tube (idx_t == 0) as the subtle faulty ballast fixture!
            diff_mat = mats["tube_diffuser_fault"] if idx_t == 0 else mats["tube_diffuser"]
            _box(col, f"CeilingTube_{idx_t}_A", (tx, ty - 0.06, zc - 0.06), (1.22, 0.036, 0.036), diff_mat, bevel=0.005)
            _box(col, f"CeilingTube_{idx_t}_B", (tx, ty + 0.06, zc - 0.06), (1.22, 0.036, 0.036), diff_mat, bevel=0.005)
            tube_positions.append((f"StoreTubeLight_{idx_t}", (tx, ty, zc - 0.14)))
            idx_t += 1

    # -----------------------------------------------------------------------
    # 3. GONDOLA SHELVING AISLES (货架) + 350+ STOCKED PACKAGED MERCHANDISE (商品)
    # -----------------------------------------------------------------------
    rng = random.Random(2026)
    prod_bm = bmesh.new()
    prod_uv = prod_bm.loops.layers.uv.new("UVMap")
    item_count = 0

    # Two prominent double-sided gondola aisles running along Y (perpendicular to front glass so camera sees right down the aisles!)
    # Plus one angled/horizontal snack display aisle in the left bay
    gondola_specs = [
        ("Gondola_Aisle_1", x0 + 2.35, y0 + 3.45, 0.86, 3.10, 1.56),
        ("Gondola_Aisle_2", x0 + 4.45, y0 + 3.45, 0.86, 3.10, 1.56),
        ("Gondola_Aisle_3", x0 + 6.55, y0 + 4.25, 0.86, 2.30, 1.56),
    ]
    for g_name, gx, gy, gw, gl, gh in gondola_specs:
        if not frustum.query_box(g_name, (gx - gw, gy - gl * 0.5, zf), (gx + gw, gy + gl * 0.5, zf + gh)):
            continue
        # Center spine panel, bottom kickplate, top header strip
        _box(col, f"{g_name}_Spine", (gx, gy, zf + gh * 0.5), (0.05, gl, gh), mats["shelf_white"], bevel=0.002)
        _box(col, f"{g_name}_Base", (gx, gy, zf + 0.08), (gw, gl, 0.16), mats["shelf_accent"], bevel=0.004)
        _box(col, f"{g_name}_Header", (gx, gy, zf + gh + 0.035), (0.10, gl + 0.04, 0.07), mats["shelf_accent"], bevel=0.003)

        # End-cap display facing the front glass (-Y end of gondola!)
        end_y = gy - gl * 0.5 - 0.18
        _box(col, f"{g_name}_EndCapBase", (gx, end_y, zf + 0.08), (gw, 0.36, 0.16), mats["shelf_accent"], bevel=0.003)

        shelf_zs = [zf + 0.17, zf + 0.50, zf + 0.83, zf + 1.16, zf + 1.44]
        for s_i, sz in enumerate(shelf_zs):
            # Full-width shelf board + price-tag rail
            _box(col, f"{g_name}_Tier_{s_i}", (gx, gy, sz), (gw, gl, 0.025), mats["shelf_white"], bevel=0.002)
            _box(col, f"{g_name}_EndTier_{s_i}", (gx, end_y, sz), (gw - 0.04, 0.34, 0.025), mats["shelf_white"], bevel=0.002)

            # Populate BOTH sides of each shelf + end-cap with real-scale merchandise!
            for side_sign in (-1.0, 1.0):
                px_row = gx + side_sign * (gw * 0.28)
                y_cur = gy - gl * 0.46
                y_end = gy + gl * 0.46
                while y_cur < y_end:
                    tile = (s_i * 3 + int((y_cur - gy + 3.0) * 2.1) + (0 if side_sign < 0 else 5)) % 16
                    if rng.random() < 0.08:
                        # Realistic small gap where a customer bought an item
                        y_cur += 0.12
                        continue
                    if s_i in (1, 2) and (tile % 2 == 0):
                        # Beverage bottles / cans
                        r_b = rng.uniform(0.030, 0.036)
                        h_b = rng.uniform(0.15, 0.21)
                        _make_uv_bottle(prod_bm, prod_uv, (px_row, y_cur, sz + 0.013 + h_b * 0.5), r_b, h_b, tile)
                        y_cur += r_b * 2.55
                    else:
                        # Snack boxes / noodle packs / milk cartons
                        w_p = rng.uniform(0.11, 0.16)
                        d_p = rng.uniform(0.09, 0.15)
                        h_p = rng.uniform(0.16, 0.24)
                        _make_uv_product_box(prod_bm, prod_uv, (px_row, y_cur + d_p * 0.5, sz + 0.013 + h_p * 0.5), (w_p, d_p, h_p), tile)
                        y_cur += d_p + 0.025
                    item_count += 1

            # Stock the front-facing end-cap (directly faces the storefront glass!)
            x_cur = gx - gw * 0.40
            while x_cur < gx + gw * 0.40:
                tile = (s_i * 4 + int((x_cur - gx + 1.0) * 4.0)) % 16
                h_p = rng.uniform(0.16, 0.23)
                _make_uv_product_box(prod_bm, prod_uv, (x_cur, end_y - 0.02, sz + 0.013 + h_p * 0.5), (0.12, 0.14, h_p), tile)
                x_cur += 0.145
                item_count += 1

    # -----------------------------------------------------------------------
    # 4. FRONT-WINDOW MAGAZINE & HOT-DRINK RACK (Right inside Front-Left glass bay!)
    # -----------------------------------------------------------------------
    mag_x0, mag_x1 = x0 + 0.35, x0 + 2.85
    mag_y = y0 + 0.42
    _box(col, "WindowRack_Frame", (0.5 * (mag_x0 + mag_x1), mag_y, zf + 0.52), (mag_x1 - mag_x0, 0.36, 1.04), mats["shelf_white"], bevel=0.004)
    for tier_z in (zf + 0.36, zf + 0.72, zf + 1.04):
        x_m = mag_x0 + 0.15
        while x_m < mag_x1 - 0.15:
            _make_uv_product_box(prod_bm, prod_uv, (x_m, mag_y - 0.04, tier_z + 0.11), (0.18, 0.05, 0.23), rng.randint(0, 15))
            x_m += 0.22
            item_count += 1

    # -----------------------------------------------------------------------
    # 5. BACK-WALL REFRIGERATED BEVERAGE COOLERS (冷饮柜 — 4 glass doors, lit inside!)
    # -----------------------------------------------------------------------
    cooler_y = y1 - 0.55
    cooler_x0 = x0 + 0.55
    cooler_w = 5.40
    cooler_h = 2.18
    cooler_d = 0.78
    _box(col, "BeverageCooler_Cabinet", (cooler_x0 + cooler_w * 0.5, cooler_y, zf + cooler_h * 0.5), (cooler_w, cooler_d, cooler_h), mats["cooler_body"], bevel=0.008)
    # Recessed interior light-white back liner
    _box(col, "BeverageCooler_InnerBack", (cooler_x0 + cooler_w * 0.5, cooler_y + cooler_d * 0.42, zf + cooler_h * 0.52), (cooler_w - 0.18, 0.04, cooler_h - 0.36), mats["store_wall"], bevel=0.0)

    cooler_strip_positions: List[Tuple[str, Tuple[float, float, float]]] = []
    # 5 shelves of colorful chilled drinks + 4 vertical glass cooler doors
    for cs_i in range(5):
        cz = zf + 0.35 + cs_i * 0.34
        _box(col, f"CoolerShelf_{cs_i}", (cooler_x0 + cooler_w * 0.5, cooler_y, cz), (cooler_w - 0.20, cooler_d - 0.16, 0.02), mats["shelf_white"], bevel=0.001)
        x_b = cooler_x0 + 0.24
        while x_b < cooler_x0 + cooler_w - 0.24:
            tile = (cs_i * 3 + int((x_b - cooler_x0) * 1.4)) % 12
            _make_uv_bottle(prod_bm, prod_uv, (x_b, cooler_y - 0.12, cz + 0.105), 0.032, 0.19, tile)
            x_b += 0.095
            item_count += 1

    door_w_c = (cooler_w - 0.20) / 4.0
    for d_i in range(4):
        dx = cooler_x0 + 0.10 + (d_i + 0.5) * door_w_c
        # Vertical aluminum door frame stiles + handle
        _box(col, f"CoolerDoorFrameL_{d_i}", (dx - door_w_c * 0.48, cooler_y - cooler_d * 0.48, zf + cooler_h * 0.52), (0.04, 0.04, cooler_h - 0.32), mats["anodized_alu"], bevel=0.002)
        _box(col, f"CoolerDoorHandle_{d_i}", (dx + door_w_c * 0.38, cooler_y - cooler_d * 0.53, zf + 1.15), (0.025, 0.05, 0.42), mats["galv_steel"], bevel=0.002)
        # TRUE glass cooler door
        cg = _box(col, f"CoolerGlassDoor_{d_i}", (dx, cooler_y - cooler_d * 0.48, zf + cooler_h * 0.52), (door_w_c - 0.08, 0.008, cooler_h - 0.38), mats["storefront_glass"], bevel=0.0)
        cg["is_window_glass"] = True
        if d_i in (0, 2):
            cooler_strip_positions.append((f"CoolerLight_{d_i}", (dx + door_w_c * 0.5, cooler_y - 0.18, zf + cooler_h - 0.24)))

    # -----------------------------------------------------------------------
    # 6. CHECKOUT COUNTER (收银台) + POS + HOT ODEN CASE + COFFEE MAKER + MENU BOARD
    # -----------------------------------------------------------------------
    # Positioned in the front-right zone (X: 8.6 -> 12.6, Y: 4.5 -> 5.4), clearly visible through right storefront bay!
    cnt_x = x0 + 8.45
    cnt_y = y0 + 2.25
    cnt_len = 3.20
    cnt_d = 0.72
    cnt_h = 0.92
    _box(col, "Checkout_MainBody", (cnt_x, cnt_y, zf + cnt_h * 0.5), (cnt_len, cnt_d, cnt_h), mats["counter_wood"], bevel=0.006)
    _box(col, "Checkout_CounterTop", (cnt_x, cnt_y, zf + cnt_h + 0.025), (cnt_len + 0.06, cnt_d + 0.06, 0.05), mats["counter_top"], bevel=0.006)
    # L-return wing
    _box(col, "Checkout_WingBody", (cnt_x + cnt_len * 0.5 - 0.35, cnt_y + 0.95, zf + cnt_h * 0.5), (0.70, 1.30, cnt_h), mats["counter_wood"], bevel=0.006)
    _box(col, "Checkout_WingTop", (cnt_x + cnt_len * 0.5 - 0.35, cnt_y + 0.95, zf + cnt_h + 0.025), (0.74, 1.34, 0.05), mats["counter_top"], bevel=0.006)

    # POS Touchscreen Terminal + Cash Drawer + Thermal Printer
    z_top = zf + cnt_h + 0.05
    _box(col, "POS_CashDrawer", (cnt_x - 0.55, cnt_y + 0.05, z_top + 0.055), (0.42, 0.40, 0.11), mats["pos_dark"], bevel=0.003)
    _box(col, "POS_Stand", (cnt_x - 0.55, cnt_y + 0.06, z_top + 0.22), (0.10, 0.10, 0.24), mats["pos_dark"], bevel=0.002)
    _box(col, "POS_Monitor", (cnt_x - 0.55, cnt_y + 0.02, z_top + 0.38), (0.36, 0.05, 0.26), mats["pos_dark"], bevel=0.004)
    _box(col, "POS_ScreenGlow", (cnt_x - 0.55, cnt_y - 0.008, z_top + 0.38), (0.31, 0.01, 0.21), mats["pos_screen"], bevel=0.0)
    _box(col, "POS_ReceiptPrinter", (cnt_x - 0.15, cnt_y + 0.04, z_top + 0.08), (0.15, 0.20, 0.16), mats["pos_dark"], bevel=0.003)

    # Hot Oden Cooker & Steamed Bun Glass Warmer Case (关东煮/包子保温柜)
    _box(col, "OdenCooker_Base", (cnt_x + 0.45, cnt_y - 0.02, z_top + 0.10), (0.62, 0.44, 0.20), mats["galv_steel"], bevel=0.004)
    og = _box(col, "OdenCooker_GlassGuard", (cnt_x + 0.45, cnt_y - 0.22, z_top + 0.30), (0.60, 0.008, 0.24), mats["storefront_glass"], bevel=0.0)
    og["is_window_glass"] = True

    _box(col, "BunWarmer_Base", (cnt_x + 1.15, cnt_y + 0.02, z_top + 0.08), (0.46, 0.42, 0.16), mats["shelf_accent"], bevel=0.004)
    bg = _box(col, "BunWarmer_GlassCase", (cnt_x + 1.15, cnt_y + 0.02, z_top + 0.38), (0.44, 0.40, 0.44), mats["storefront_glass"], bevel=0.0)
    bg["is_window_glass"] = True

    # Coffee Machine on L-return
    _box(col, "CoffeeMachine_Body", (cnt_x + cnt_len * 0.5 - 0.35, cnt_y + 0.95, z_top + 0.28), (0.38, 0.48, 0.56), mats["pos_dark"], bevel=0.008)

    # Behind-Counter Illuminated Menu Board & Cigarette Shelf Cabinet (facing -Y toward storefront glass)
    back_cnt_y = cnt_y + 1.48
    _box(col, "BackCounter_Cabinet", (cnt_x, back_cnt_y, zf + 1.05), (2.90, 0.38, 2.10), mats["shelf_white"], bevel=0.005)
    # Menu board panel with crisp readable UV-mapped menu_board texture
    mb_mesh = bpy.data.meshes.new("InteriorMenuBoard_Mesh")
    mb_bm = bmesh.new()
    mb_uv = mb_bm.loops.layers.uv.new("UVMap")
    mx0, mx1 = cnt_x - 1.35, cnt_x + 1.35
    mz0, mz1 = zf + 2.16, zf + 2.98
    my = back_cnt_y - 0.20
    v0 = mb_bm.verts.new((mx0, my, mz0))
    v1 = mb_bm.verts.new((mx1, my, mz0))
    v2 = mb_bm.verts.new((mx1, my, mz1))
    v3 = mb_bm.verts.new((mx0, my, mz1))
    mf = mb_bm.faces.new((v0, v1, v2, v3))
    mf.loops[0][mb_uv].uv = (0.0, 0.0)
    mf.loops[1][mb_uv].uv = (1.0, 0.0)
    mf.loops[2][mb_uv].uv = (1.0, 1.0)
    mf.loops[3][mb_uv].uv = (0.0, 1.0)
    mb_bm.normal_update()
    mb_bm.to_mesh(mb_mesh)
    mb_bm.free()
    mb_obj = bpy.data.objects.new("Interior_MenuBoard", mb_mesh)
    mb_obj.data.materials.append(mats["menu_board"])
    col.objects.link(mb_obj)

    # Finalize batched merchandise mesh (fast to build & render, 350+ unique UV-mapped products!)
    prod_mesh = bpy.data.meshes.new("Store_Merchandise_Mesh")
    prod_bm.normal_update()
    prod_bm.to_mesh(prod_mesh)
    prod_bm.free()
    prod_obj = bpy.data.objects.new("Store_Merchandise_Batch", prod_mesh)
    prod_obj.data.materials.append(mats["product_atlas"])
    prod_obj["product_item_count"] = item_count
    col.objects.link(prod_obj)

    return col, tube_positions, cooler_strip_positions
