"""
Layered restrained night lighting, independent non-periodic light faults,
starless overcast cloud sky, wind-angled multi-depth rain streaks, ground splash
crowns, and subtle atmospheric mist.

Lighting Hierarchy (strictly calibrated to illuminate rather than dazzle):
  1. Overcast urban night sky fill (starless cloud deck, cool slate ambient -> no dead black)
  2. Corner streetlamp primary key lighting (warm 3300K, realistic fixture & hood)
  3. Convenience store interior ceiling tubes & cooler strips (brighter, controlled, unclipped)
  4. Faint recessed residential interior lights (barely lit forgotten-lamp glow)
  5. Localized colored lightbox signage (fascia & blade sign with independent irregular faults)
"""

import math
import random
from typing import Dict, List, Tuple

import bmesh
import bpy
from mathutils import Euler, Vector

import config


# ---------------------------------------------------------------------------
# Aperiodic / Non-Periodic Independent Light Fault Simulator
# ---------------------------------------------------------------------------
def generate_aperiodic_fault_curve(
    seed: int,
    frame_start: int,
    frame_end: int,
    nominal_val: float,
    mode: str = "subtle_sag",
    hero_frame: int = config.HERO_FRAME,
) -> Dict[int, float]:
    """
    Generate an irregular, non-repeating, unpredictable brightness curve across
    [frame_start, frame_end] using an inhomogeneous Markov state machine with
    exponential/heavy-tailed dwell times (strictly non-periodic!).

    Modes:
      - 'subtle_sag': Aging lightbox fluorescent tube (mostly stable, occasional
                      irregular voltage sags & brief rapid stutters)
      - 'erratic_blade': Failing outdoor ballast (unpredictable full blackouts,
                         stuttering reignition bursts / 爆闪, irregular recovery)
      - 'interior_ballast': Interior ceiling tube (mostly steady, rare sharp dip)
    """
    rng = random.Random(seed)
    curve: Dict[int, float] = {}

    state = "ON"
    dwell = rng.randint(4, 15)

    for frame in range(frame_start, frame_end + 1):
        # Keep hero frame well-lit so primary still render showcases full scene readability
        if frame == hero_frame:
            curve[frame] = nominal_val * (0.94 if mode != "erratic_blade" else 0.88)
            continue

        dwell -= 1
        if dwell <= 0:
            r = rng.random()
            if mode == "erratic_blade":
                if state == "ON":
                    if r < 0.42:
                        state = "OFF"
                        dwell = max(1, int(rng.expovariate(0.18)))
                    elif r < 0.78:
                        state = "STUTTER"
                        dwell = rng.randint(2, 7)
                    else:
                        state = "FLASH"
                        dwell = rng.randint(1, 2)
                elif state == "OFF":
                    if r < 0.60:
                        state = "STUTTER"
                        dwell = rng.randint(2, 6)
                    elif r < 0.85:
                        state = "FLASH"
                        dwell = 1
                    else:
                        state = "ON"
                        dwell = max(3, int(rng.expovariate(0.11)))
                else:  # STUTTER or FLASH
                    if r < 0.48:
                        state = "ON"
                        dwell = max(4, int(rng.expovariate(0.10)))
                    elif r < 0.82:
                        state = "OFF"
                        dwell = max(1, int(rng.expovariate(0.24)))
                    else:
                        state = "FLASH"
                        dwell = 1
            elif mode == "subtle_sag":
                if state == "ON":
                    if r < 0.65:
                        state = "SAG"
                        dwell = rng.randint(1, 5)
                    else:
                        state = "STUTTER"
                        dwell = rng.randint(2, 4)
                else:
                    state = "ON"
                    dwell = max(5, int(rng.expovariate(0.08)))
            else:  # interior_ballast
                if state == "ON":
                    state = "SAG" if r < 0.7 else "STUTTER"
                    dwell = rng.randint(1, 4)
                else:
                    state = "ON"
                    dwell = max(8, int(rng.expovariate(0.06)))

        # Emit brightness multiplier for current state (with continuous micro jitter)
        jitter = rng.uniform(-0.03, 0.03)
        if state == "ON":
            mult = 1.0 + jitter
        elif state == "SAG":
            mult = rng.uniform(0.42, 0.72)
        elif state == "STUTTER":
            mult = rng.choice([0.06, 0.18, 0.55, 0.92]) * rng.uniform(0.85, 1.15)
        elif state == "FLASH":
            # Irregular arc reignition burst (爆闪), capped so it never blows out whole frame
            mult = rng.uniform(1.35, 1.75)
        else:  # OFF
            mult = rng.uniform(0.0, 0.04)

        curve[frame] = max(0.0, nominal_val * mult)

    return curve


def _keyframe_socket(socket, curve: Dict[int, float]) -> None:
    for frame, val in curve.items():
        socket.default_value = val
        socket.keyframe_insert(data_path="default_value", frame=frame)
    # Keep transitions crisp (linear between single frames = authentic electrical response)


def _keyframe_light_energy(light_data: bpy.types.Light, curve: Dict[int, float]) -> None:
    for frame, val in curve.items():
        light_data.energy = val
        light_data.keyframe_insert(data_path="energy", frame=frame)


# ---------------------------------------------------------------------------
# Overcast Starless Night Cloud World Shader
# ---------------------------------------------------------------------------
def setup_overcast_night_world(scene: bpy.types.Scene) -> None:
    """
    Starless cloudy urban night sky providing soft cool-slate ambient fill so
    shadows retain rich detail and NEVER crush into dead black.
    """
    world = bpy.data.worlds.new("RainyNightOvercastSky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (700, 0)

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (440, 0)
    bg.inputs["Strength"].default_value = config.SKY_AMBIENT_STRENGTH

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-860, 0)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-640, 220)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Project sky ray onto flat cloud deck plane: (x/(z+0.25), y/(z+0.25))
    add_z = nt.nodes.new("ShaderNodeMath")
    add_z.operation = "ADD"
    add_z.location = (-440, 120)
    add_z.inputs[1].default_value = 0.28
    nt.links.new(sep.outputs["Z"], add_z.inputs[0])

    max_z = nt.nodes.new("ShaderNodeMath")
    max_z.operation = "MAXIMUM"
    max_z.location = (-280, 120)
    max_z.inputs[1].default_value = 0.12
    nt.links.new(add_z.outputs["Value"], max_z.inputs[0])

    div_x = nt.nodes.new("ShaderNodeMath")
    div_x.operation = "DIVIDE"
    div_x.location = (-120, 260)
    nt.links.new(sep.outputs["X"], div_x.inputs[0])
    nt.links.new(max_z.outputs["Value"], div_x.inputs[1])

    div_y = nt.nodes.new("ShaderNodeMath")
    div_y.operation = "DIVIDE"
    div_y.location = (-120, 80)
    nt.links.new(sep.outputs["Y"], div_y.inputs[0])
    nt.links.new(max_z.outputs["Value"], div_y.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (40, 180)
    nt.links.new(div_x.outputs["Value"], comb.inputs["X"])
    nt.links.new(div_y.outputs["Value"], comb.inputs["Y"])

    # Layered stratocumulus night clouds (ZERO star points!)
    n_clouds = nt.nodes.new("ShaderNodeTexNoise")
    n_clouds.location = (-120, -140)
    n_clouds.inputs["Scale"].default_value = 2.6
    n_clouds.inputs["Detail"].default_value = 7.0
    n_clouds.inputs["Roughness"].default_value = 0.62
    nt.links.new(comb.outputs["Vector"], n_clouds.inputs["Vector"])

    ramp_cloud = nt.nodes.new("ShaderNodeValToRGB")
    ramp_cloud.location = (160, 0)
    # Dark rainy cloud belly -> subtle sodium-polluted slate-blue urban cloud bounce
    ramp_cloud.color_ramp.elements[0].position = 0.25
    ramp_cloud.color_ramp.elements[0].color = (0.045, 0.068, 0.105, 1.0)
    ramp_cloud.color_ramp.elements[1].position = 0.78
    ramp_cloud.color_ramp.elements[1].color = (0.115, 0.148, 0.195, 1.0)
    nt.links.new(n_clouds.outputs["Fac"], ramp_cloud.inputs["Fac"])

    nt.links.new(ramp_cloud.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


# ---------------------------------------------------------------------------
# Streetlamp Fixture Geometry & Lights
# ---------------------------------------------------------------------------
def _build_streetlamp_pole(
    col: bpy.types.Collection,
    name: str,
    base_xy: Tuple[float, float],
    arm_dir_xy: Tuple[float, float],
    height: float,
    mats: Dict[str, bpy.types.Material],
) -> Tuple[float, float, float]:
    """Build a realistic tapered urban streetlamp pole + arm + cobra luminaire housing."""
    bx, by = base_xy
    z0 = config.Z_SIDEWALK_BASE
    ad = Vector((arm_dir_xy[0], arm_dir_xy[1], 0.0)).normalized()
    arm_len = 1.65

    # Vertical tapered metal pole
    mesh = bpy.data.meshes.new(name + "_PoleMesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.095, radius2=0.055, depth=height)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    pole = bpy.data.objects.new(name + "_Pole", mesh)
    pole.location = (bx, by, z0 + height * 0.5)
    pole.data.materials.append(mats["dark_iron"])
    col.objects.link(pole)

    # Base plinth collar
    bm2 = bmesh.new()
    bmesh.ops.create_cone(bm2, cap_ends=True, cap_tris=False, segments=12, radius1=0.16, radius2=0.13, depth=0.35)
    m2 = bpy.data.meshes.new(name + "_BaseMesh")
    bm2.to_mesh(m2)
    bm2.free()
    base_o = bpy.data.objects.new(name + "_Base", m2)
    base_o.location = (bx, by, z0 + 0.175)
    base_o.data.materials.append(mats["dark_iron"])
    col.objects.link(base_o)

    # Diagonal bracket arm reaching out over the wet crosswalk
    arm_start = Vector((bx, by, z0 + height - 0.15))
    arm_end = arm_start + ad * arm_len + Vector((0.0, 0.0, 0.25))
    arm_mid = 0.5 * (arm_start + arm_end)
    arm_vec = arm_end - arm_start
    bm3 = bmesh.new()
    bmesh.ops.create_cone(bm3, cap_ends=True, cap_tris=False, segments=10, radius1=0.035, radius2=0.028, depth=arm_vec.length)
    m3 = bpy.data.meshes.new(name + "_ArmMesh")
    bm3.to_mesh(m3)
    bm3.free()
    arm_o = bpy.data.objects.new(name + "_Arm", m3)
    arm_o.location = arm_mid
    arm_o.rotation_mode = "QUATERNION"
    arm_o.rotation_quaternion = arm_vec.normalized().to_track_quat("Z", "Y")
    arm_o.data.materials.append(mats["galv_steel"])
    col.objects.link(arm_o)

    # Cobra luminaire hood & warm lens diffuser
    yaw = math.atan2(ad.y, ad.x)
    bm4 = bmesh.new()
    bmesh.ops.create_cube(bm4, size=1.0)
    bmesh.ops.scale(bm4, vec=(0.56, 0.24, 0.12), verts=bm4.verts)
    bmesh.ops.bevel(bm4, geom=list(bm4.edges), offset=0.02, segments=2, affect="EDGES", clamp_overlap=True)
    m4 = bpy.data.meshes.new(name + "_HoodMesh")
    bm4.to_mesh(m4)
    bm4.free()
    hood = bpy.data.objects.new(name + "_Hood", m4)
    hood.location = arm_end
    hood.rotation_euler = (0.0, 0.0, yaw)
    hood.data.materials.append(mats["dark_iron"])
    col.objects.link(hood)

    bm5 = bmesh.new()
    bmesh.ops.create_cube(bm5, size=1.0)
    bmesh.ops.scale(bm5, vec=(0.42, 0.18, 0.025), verts=bm5.verts)
    m5 = bpy.data.meshes.new(name + "_LensMesh")
    bm5.to_mesh(m5)
    bm5.free()
    lens = bpy.data.objects.new(name + "_Lens", m5)
    lens.location = arm_end + Vector((0.0, 0.0, -0.065))
    lens.rotation_euler = (0.0, 0.0, yaw)
    lens.data.materials.append(mats["streetlamp_lens"])
    col.objects.link(lens)

    return (arm_end.x, arm_end.y, arm_end.z - 0.12)


# ---------------------------------------------------------------------------
# Wind-Angled Multi-Depth Rain Streaks & Ground Splashes
# ---------------------------------------------------------------------------
def _build_rain_and_splashes(
    col: bpy.types.Collection,
    mats: Dict[str, bpy.types.Material],
    frustum,
) -> None:
    """
    Create physically oriented wind-tilted rain streaks across 3 perspective depth
    tiers (strictly within the camera frustum!) plus ground splash crowns on wet
    road puddles, crosswalk, curb, and sidewalk.
    """
    rain_dir = Vector(config.RAIN_DIR).normalized()
    # Build orthonormal basis around rain_dir
    up_ref = Vector((1.0, 0.0, 0.0)) if abs(rain_dir.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    perp1 = rain_dir.cross(up_ref).normalized()
    perp2 = rain_dir.cross(perp1).normalized()

    rng = random.Random(9001)
    bm_rain = bmesh.new()

    # 3 depth tiers with realistic perspective streak lengths & thicknesses
    # Near camera (foreground rain threads), mid crosswalk/storefront, far upper facade
    tiers = [
        # (name, count, x_range, y_range, z_range, length_range, radius_range)
        ("Near", 140, (-5.5, 1.0),  (-7.5, -2.5), (0.5, 4.2),  (0.28, 0.44), (0.0014, 0.0022)),
        ("Mid",  280, (-3.5, 10.5), (-4.5, 4.0),  (0.3, 8.2),  (0.38, 0.58), (0.0020, 0.0032)),
        ("Far",  200, (-5.0, 15.0), (1.0, 12.0),  (1.5, 12.5), (0.52, 0.78), (0.0028, 0.0042)),
    ]
    total_streaks = 0
    for _, count, xr, yr, zr, lr, rr in tiers:
        for _ in range(count):
            cx = rng.uniform(*xr)
            cy = rng.uniform(*yr)
            cz = rng.uniform(*zr)
            # Keep rain outside the enclosed store interior (X > 2.6 and Y > 2.8 and Z < 9.75)
            if cx > config.BLDG_X0 - 0.15 and cy > config.BLDG_Y0 - 0.15 and cz < config.Z_ROOF_SLAB + 0.5:
                continue
            # Also keep rain out of canopy shelter zone directly under overhang
            if config.BLDG_X0 - 0.4 < cx < config.BLDG_X1 and config.BLDG_Y0 - config.CANOPY_DEPTH < cy < config.BLDG_Y0 and cz < config.CANOPY_Z:
                continue

            length = rng.uniform(*lr)
            rad = rng.uniform(*rr)
            p_top = Vector((cx, cy, cz)) - rain_dir * (length * 0.5)
            p_bot = Vector((cx, cy, cz)) + rain_dir * (length * 0.5)

            # Cross-ribbon (2 orthogonal narrow quads) so streak catches glints from any angle
            for p_vec in (perp1, perp2):
                v0 = bm_rain.verts.new(p_top - p_vec * rad)
                v1 = bm_rain.verts.new(p_top + p_vec * rad)
                v2 = bm_rain.verts.new(p_bot + p_vec * rad)
                v3 = bm_rain.verts.new(p_bot - p_vec * rad)
                bm_rain.faces.new((v0, v1, v2, v3))
            total_streaks += 1

    bm_rain.normal_update()
    rain_mesh = bpy.data.meshes.new("RainStreaks_Mesh")
    bm_rain.to_mesh(rain_mesh)
    bm_rain.free()
    rain_obj = bpy.data.objects.new("Atmosphere_RainStreaks", rain_mesh)
    rain_obj.data.materials.append(mats["rain_streak"])
    rain_obj["rain_streak_count"] = total_streaks
    rain_obj["wind_tilt_deg"] = round(math.degrees(math.acos(abs(config.RAIN_DIR[2]))), 2)
    col.objects.link(rain_obj)

    # Ground splash crowns & micro rebound droplets strictly on wet surfaces
    bm_sp = bmesh.new()
    splash_zones = [
        # (count, x_range, y_range, z_surface)
        (95, (-3.8, 7.5), (-5.2, -0.35), config.Z_ROAD_PUDDLE_FILM + 0.001),
        (35, (-3.6, -0.35), (0.3, 6.2),  config.Z_ROAD_PUDDLE_FILM + 0.001),
        (45, (0.4, 9.5), (0.4, 2.15),    config.Z_SIDEWALK_PUDDLE + 0.001),
    ]
    splash_count = 0
    for cnt, xr, yr, zs in splash_zones:
        for _ in range(cnt):
            sx = rng.uniform(*xr)
            sy = rng.uniform(*yr)
            r_base = rng.uniform(0.014, 0.032)
            r_top = r_base * rng.uniform(1.6, 2.3)
            h_sp = rng.uniform(0.018, 0.046)
            segs = 7
            ring_b = []
            ring_t = []
            for k in range(segs):
                a = 2.0 * math.pi * k / segs + rng.uniform(-0.15, 0.15)
                ring_b.append(bm_sp.verts.new((sx + r_base * math.cos(a), sy + r_base * math.sin(a), zs)))
                ring_t.append(bm_sp.verts.new((sx + r_top * math.cos(a), sy + r_top * math.sin(a), zs + h_sp * rng.uniform(0.7, 1.2))))
            for k in range(segs):
                kn = (k + 1) % segs
                bm_sp.faces.new((ring_b[k], ring_b[kn], ring_t[kn], ring_t[k]))
            splash_count += 1

    bm_sp.normal_update()
    sp_mesh = bpy.data.meshes.new("RainSplashes_Mesh")
    bm_sp.to_mesh(sp_mesh)
    bm_sp.free()
    sp_obj = bpy.data.objects.new("Atmosphere_RainSplashes", sp_mesh)
    sp_obj.data.materials.append(mats["splash_water"])
    sp_obj["splash_crown_count"] = splash_count
    col.objects.link(sp_obj)


def _build_thin_mist_volume(col: bpy.types.Collection) -> bpy.types.Object:
    """
    Bounded low-density Volume Scatter domain providing subtle distance attenuation
    and natural streetlamp atmospheric cone without milky white fog haze.
    """
    mat = bpy.data.materials.new("Mat_ThinAtmosphericMist")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    vol = nt.nodes.new("ShaderNodeVolumeScatter")
    vol.location = (100, 0)
    vol.inputs["Color"].default_value = (0.58, 0.68, 0.80, 1.0)
    vol.inputs["Density"].default_value = config.MIST_DENSITY
    vol.inputs["Anisotropy"].default_value = config.MIST_ANISOTROPY
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(42.0, 42.0, 22.0), verts=bm.verts)
    mesh = bpy.data.meshes.new("ThinMistDomain_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Atmosphere_ThinMistDomain", mesh)
    obj.location = (2.0, 4.0, 10.5)
    obj.data.materials.append(mat)
    obj.display_type = "WIRE"
    col.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Master Lighting, Fault Animation & Render Engine Setup
# ---------------------------------------------------------------------------
def build_lighting_and_atmosphere(
    scene: bpy.types.Scene,
    mats: Dict[str, bpy.types.Material],
    frustum,
    tube_positions: List[Tuple[str, Tuple[float, float, float]]],
    cooler_positions: List[Tuple[str, Tuple[float, float, float]]],
    res_light_sockets: List[Tuple[str, Tuple[float, float, float]]],
) -> Tuple[bpy.types.Collection, Dict[str, Dict[int, float]]]:
    """Build all 5 lighting tiers, independent light faults, rain, splashes, and mist."""
    col = bpy.data.collections.new("Lighting_And_Atmosphere")
    scene.collection.children.link(col)

    # Tier 1: Overcast Starless Night Cloud Sky
    setup_overcast_night_world(scene)

    # Tier 2: Streetlamp Primary Key Lighting (Corner + Down-street Rhythm)
    # Tier 2: Streetlamp Primary Key Lighting (Positioned cleanly clear of corner blade sign!)
    # Lamp 1: Side-street curb illuminating side crosswalk, corner puddles & side-wall facade
    lamp1_pos = _build_streetlamp_pole(col, "Streetlamp_SideCorner", (0.38, 6.10), (-1.0, -0.25), 6.20, mats)
    l1_data = bpy.data.lights.new("Light_Streetlamp_SideCorner", type="SPOT")
    l1_data.energy = config.STREETLAMP_POWER_W
    l1_data.color = (1.0, 0.77, 0.50)  # Realistic warm sodium/3300K streetlamp
    l1_data.spot_size = math.radians(122.0)
    l1_data.spot_blend = 0.55
    l1_data.shadow_soft_size = 0.30
    l1_obj = bpy.data.objects.new("Light_Streetlamp_SideCorner", l1_data)
    l1_obj.location = lamp1_pos
    l1_obj.rotation_euler = (math.radians(-10.0), math.radians(12.0), 0.0)
    col.objects.link(l1_obj)

    # Lamp 2: Front-street curb illuminating front crosswalk, puddles & store approach
    lamp2_pos = _build_streetlamp_pole(col, "Streetlamp_FrontRight", (11.6, 0.38), (-0.35, -1.0), 6.20, mats)
    l2_data = bpy.data.lights.new("Light_Streetlamp_FrontRight", type="SPOT")
    l2_data.energy = config.STREETLAMP_POWER_W * 0.95
    l2_data.color = (1.0, 0.76, 0.48)
    l2_data.spot_size = math.radians(122.0)
    l2_data.spot_blend = 0.55
    l2_data.shadow_soft_size = 0.30
    l2_obj = bpy.data.objects.new("Light_Streetlamp_FrontRight", l2_data)
    l2_obj.location = lamp2_pos
    l2_obj.rotation_euler = (math.radians(12.0), math.radians(-10.0), 0.0)
    col.objects.link(l2_obj)

    # Warm alley bulkhead lamp mounted above side-wall aged posters (illuminates curled edges!)
    bm_bh = bmesh.new()
    bmesh.ops.create_cube(bm_bh, size=1.0)
    bmesh.ops.scale(bm_bh, vec=(0.14, 0.28, 0.14), verts=bm_bh.verts)
    m_bh = bpy.data.meshes.new("SideBulkhead_Mesh")
    bm_bh.to_mesh(m_bh)
    bm_bh.free()
    bh_obj = bpy.data.objects.new("SideAlley_BulkheadHousing", m_bh)
    bh_obj.location = (config.BLDG_X0 - 0.07, 8.75, 2.95)
    bh_obj.data.materials.append(mats["dark_iron"])
    col.objects.link(bh_obj)

    bh_light = bpy.data.lights.new("Light_SideWallBulkhead", type="SPOT")
    bh_light.energy = 28.0
    bh_light.color = (1.0, 0.78, 0.52)
    bh_light.spot_size = math.radians(115.0)
    bh_light.spot_blend = 0.65
    bh_light.shadow_soft_size = 0.12
    bh_lobj = bpy.data.objects.new("Light_SideWallBulkhead", bh_light)
    bh_lobj.location = (config.BLDG_X0 - 0.22, 8.75, 2.86)
    bh_lobj.rotation_euler = (0.0, math.radians(-14.0), 0.0)
    col.objects.link(bh_lobj)

    # Tier 3: Controlled Convenience Store Interior Ceiling Tubes & Cooler Strips
    fault_tube_light_data = None
    for idx, (tname, tpos) in enumerate(tube_positions):
        ldata = bpy.data.lights.new(tname, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = 1.18
        ldata.size_y = 0.26
        ldata.energy = config.STORE_TUBE_POWER_W
        ldata.color = (0.94, 0.98, 0.96)  # Clean cool-neutral 4700K store fluorescent
        lobj = bpy.data.objects.new(tname, ldata)
        lobj.location = tpos
        col.objects.link(lobj)
        if idx == 0:
            fault_tube_light_data = ldata

    for cname, cpos in cooler_positions:
        ldata = bpy.data.lights.new(cname, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = 1.60
        ldata.size_y = 0.14
        ldata.energy = config.COOLER_STRIP_POWER_W
        ldata.color = (0.86, 0.94, 1.0)  # Crisp chilled 5800K cooler strip
        lobj = bpy.data.objects.new(cname, ldata)
        lobj.location = cpos
        lobj.rotation_euler = (math.radians(65.0), 0.0, 0.0)
        col.objects.link(lobj)

    # Tier 4: Extremely Faint Recessed Residential Room Lights (like forgotten lamps)
    for rname, rpos in res_light_sockets:
        ldata = bpy.data.lights.new(rname, type="POINT")
        is_dist = "Distant" in rname
        ldata.energy = config.DISTANT_WINDOW_DIM_POWER_W if is_dist else config.RES_WINDOW_DIM_POWER_W
        ldata.color = (1.0, 0.72, 0.42)  # Warm 2700K residential bulb
        ldata.shadow_soft_size = 0.18
        lobj = bpy.data.objects.new(rname, ldata)
        lobj.location = rpos
        col.objects.link(lobj)

    # Tier 5: Subtle Local Canopy Underside Bounce from Backlit Fascia Sign
    fascia_spill = bpy.data.lights.new("Light_FasciaSignSpill", type="AREA")
    fascia_spill.shape = "RECTANGLE"
    fascia_spill.size = 8.8
    fascia_spill.size_y = 0.45
    fascia_spill.energy = 28.0
    fascia_spill.color = (0.92, 0.96, 0.90)
    fs_obj = bpy.data.objects.new("Light_FasciaSignSpill", fascia_spill)
    fs_obj.location = (config.BLDG_X0 + 5.2, config.BLDG_Y0 - config.CANOPY_DEPTH - 0.12, config.CANOPY_Z + 0.34)
    fs_obj.rotation_euler = (math.radians(82.0), 0.0, 0.0)
    col.objects.link(fs_obj)

    # -----------------------------------------------------------------------
    # INDEPENDENT NON-PERIODIC LIGHT FAULT ANIMATION CURVES
    # -----------------------------------------------------------------------
    fault_curves: Dict[str, Dict[int, float]] = {}

    # Fault 1: Main Fascia Signbox (subtle independent aging tube sag)
    curve_fascia = generate_aperiodic_fault_curve(
        config.FAULT_SEED_FASCIA, config.FRAME_START, config.FRAME_END,
        config.SIGN_EMISSION_STRENGTH, mode="subtle_sag"
    )
    fault_curves["fascia_lightbox"] = curve_fascia
    fascia_bsdf = mats["sign_fascia"].node_tree.nodes.get("LightboxBSDF")
    if fascia_bsdf:
        _keyframe_socket(fascia_bsdf.inputs["Emission Strength"], curve_fascia)
    _keyframe_light_energy(
        fascia_spill,
        {f: 28.0 * (v / max(1e-4, config.SIGN_EMISSION_STRENGTH)) for f, v in curve_fascia.items()},
    )

    # Fault 2: Projecting Vertical Blade Sign (irregular dark-outs + erratic reignition bursts)
    curve_blade = generate_aperiodic_fault_curve(
        config.FAULT_SEED_BLADE, config.FRAME_START, config.FRAME_END,
        config.BLADE_SIGN_EMISSION_STRENGTH, mode="erratic_blade"
    )
    fault_curves["blade_lightbox"] = curve_blade
    blade_bsdf = mats["sign_blade"].node_tree.nodes.get("LightboxBSDF")
    if blade_bsdf:
        _keyframe_socket(blade_bsdf.inputs["Emission Strength"], curve_blade)

    # Fault 3: Interior Front-Left Ceiling Tube (rare independent ballast dip)
    curve_tube = generate_aperiodic_fault_curve(
        config.FAULT_SEED_INTERIOR_TUBE, config.FRAME_START, config.FRAME_END,
        config.STORE_TUBE_POWER_W, mode="interior_ballast"
    )
    fault_curves["interior_tube_0"] = curve_tube
    if fault_tube_light_data:
        _keyframe_light_energy(fault_tube_light_data, curve_tube)
    for node in mats["tube_diffuser_fault"].node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            _keyframe_socket(
                node.inputs["Emission Strength"],
                {f: 3.6 * (v / max(1e-4, config.STORE_TUBE_POWER_W)) for f, v in curve_tube.items()},
            )
            break

    # -----------------------------------------------------------------------
    # Rain Streaks, Ground Splash Crowns & Thin Atmospheric Mist
    # -----------------------------------------------------------------------
    _build_rain_and_splashes(col, mats, frustum)
    _build_thin_mist_volume(col)

    # -----------------------------------------------------------------------
    # Physically Calibrated Cycles + AgX Render Settings
    # -----------------------------------------------------------------------
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    # Keep denoising off by default so distro Blender builds without OpenImageDenoiser render cleanly
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 2.8

    # AgX filmic tone-mapping for restrained, non-blinding night highlights
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.55
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    return col, fault_curves
