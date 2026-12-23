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
import os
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
    # Deep moody slate-blue storm clouds -> subtle misty urban skyglow bounce
    ramp_cloud.color_ramp.elements[0].position = 0.24
    ramp_cloud.color_ramp.elements[0].color = (0.060, 0.095, 0.152, 1.0)
    ramp_cloud.color_ramp.elements[1].position = 0.76
    ramp_cloud.color_ramp.elements[1].color = (0.145, 0.195, 0.268, 1.0)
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
    Create animated wind-angled falling rain sheets (4 cyclic interleaved layers
    moving continuously along config.RAIN_DIR every frame across 1..120) plus
    4 cyclic pulsing ground splash crown groups on wet puddles, crosswalk & curb.
    """
    rain_dir = Vector(config.RAIN_DIR).normalized()
    up_ref = Vector((1.0, 0.0, 0.0)) if abs(rain_dir.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    perp1 = rain_dir.cross(up_ref).normalized()
    perp2 = rain_dir.cross(perp1).normalized()

    rng = random.Random(9001)
    # 4 interleaved cyclic sheets so rain pours continuously when playing timeline!
    n_sheets = 4
    cycle_frames = 12
    fall_step_per_frame = 0.34  # ~8.2 m/s at 24 fps
    total_streaks = 0

    tiers = [
        # (name, count_per_sheet, x_range, y_range, z_range, length_range, radius_range)
        ("Near", 75,  (-6.2, 2.5),  (-8.5, -1.8), (0.6, 5.2),  (0.32, 0.52), (0.0017, 0.0028)),
        ("Mid",  155, (-4.5, 14.0), (-4.5, 5.5),  (0.6, 9.8),  (0.42, 0.66), (0.0022, 0.0034)),
        ("Far",  105, (-6.5, 22.0), (1.0, 15.0),  (1.5, 13.5), (0.55, 0.85), (0.0028, 0.0042)),
    ]

    for s_idx in range(n_sheets):
        bm_rain = bmesh.new()
        sheet_streaks = 0
        for _, count, xr, yr, zr, lr, rr in tiers:
            for _ in range(count):
                cx = rng.uniform(*xr)
                cy = rng.uniform(*yr)
                cz = rng.uniform(*zr)
                # Keep rain outside the enclosed store building & under-canopy shelter
                if cx > config.BLDG_X0 - 0.15 and cy > config.BLDG_Y0 - 0.15 and cz < config.Z_ROOF_SLAB + 0.5:
                    continue
                if config.BLDG_X0 - 0.4 < cx < config.BLDG_X1 and config.BLDG_Y0 - config.CANOPY_DEPTH < cy < config.BLDG_Y0 and cz < config.CANOPY_Z:
                    continue

                length = rng.uniform(*lr)
                rad = rng.uniform(*rr)
                p_top = Vector((cx, cy, cz)) - rain_dir * (length * 0.5)
                p_bot = Vector((cx, cy, cz)) + rain_dir * (length * 0.5)

                for p_vec in (perp1, perp2):
                    v0 = bm_rain.verts.new(p_top - p_vec * rad)
                    v1 = bm_rain.verts.new(p_top + p_vec * rad)
                    v2 = bm_rain.verts.new(p_bot + p_vec * rad)
                    v3 = bm_rain.verts.new(p_bot - p_vec * rad)
                    bm_rain.faces.new((v0, v1, v2, v3))
                sheet_streaks += 1
                total_streaks += 1

        bm_rain.normal_update()
        rain_mesh = bpy.data.meshes.new(f"RainStreaks_Layer{s_idx}_Mesh")
        bm_rain.to_mesh(rain_mesh)
        bm_rain.free()
        rain_obj = bpy.data.objects.new(f"Atmosphere_RainStreaks_{s_idx}", rain_mesh)
        rain_obj.data.materials.append(mats["rain_streak"])
        rain_obj["rain_streak_count"] = sheet_streaks
        rain_obj["wind_tilt_deg"] = round(math.degrees(math.acos(abs(config.RAIN_DIR[2]))), 2)
        col.objects.link(rain_obj)

        # Animate continuous wind-angled falling loop across frames 1..FRAME_END
        phase_off = s_idx * (cycle_frames // n_sheets)
        for frame in range(config.FRAME_START, config.FRAME_END + 1):
            step = ((frame - config.FRAME_START + phase_off) % cycle_frames) - (cycle_frames * 0.5)
            disp = rain_dir * (step * fall_step_per_frame)
            rain_obj.location = disp
            rain_obj.keyframe_insert(data_path="location", frame=frame)

    # 4 cyclic pulsing real-scale ground splash crown groups on wet road puddles, crosswalk & sidewalk
    splash_zones = [
        (36, (-4.5, 9.5), (-5.5, -0.35), config.Z_ROAD_PUDDLE_FILM + 0.001),
        (16, (-4.2, -0.35), (0.3, 7.5),  config.Z_ROAD_PUDDLE_FILM + 0.001),
        (20, (0.4, 12.5), (0.4, 2.20),   config.Z_SIDEWALK_PUDDLE + 0.001),
    ]
    for g_idx in range(4):
        bm_sp = bmesh.new()
        g_cnt = 0
        for cnt, xr, yr, zs in splash_zones:
            for _ in range(cnt):
                sx = rng.uniform(*xr)
                sy = rng.uniform(*yr)
                r_base = rng.uniform(0.008, 0.015)
                r_top = r_base * rng.uniform(1.6, 2.2)
                h_sp = rng.uniform(0.012, 0.028)
                segs = 7
                ring_b, ring_t = [], []
                for k in range(segs):
                    a = 2.0 * math.pi * k / segs + rng.uniform(-0.15, 0.15)
                    ring_b.append(bm_sp.verts.new((sx + r_base * math.cos(a), sy + r_base * math.sin(a), zs)))
                    ring_t.append(bm_sp.verts.new((sx + r_top * math.cos(a), sy + r_top * math.sin(a), zs + h_sp * rng.uniform(0.7, 1.2))))
                for k in range(segs):
                    kn = (k + 1) % segs
                    bm_sp.faces.new((ring_b[k], ring_b[kn], ring_t[kn], ring_t[k]))
                g_cnt += 1

        bm_sp.normal_update()
        sp_mesh = bpy.data.meshes.new(f"RainSplashes_Group{g_idx}_Mesh")
        bm_sp.to_mesh(sp_mesh)
        bm_sp.free()
        sp_obj = bpy.data.objects.new(f"Atmosphere_RainSplashes_{g_idx}", sp_mesh)
        sp_obj.data.materials.append(mats["splash_water"])
        sp_obj["splash_crown_count"] = g_cnt
        col.objects.link(sp_obj)

        # Pop splash crowns dynamically in staggered 4-frame bursts
        for frame in range(config.FRAME_START, config.FRAME_END + 1):
            phase = (frame + g_idx) % 4
            sz = 1.0 if phase == 0 else (0.55 if phase == 1 else 0.02)
            sp_obj.scale = (1.0, 1.0, sz)
            sp_obj.keyframe_insert(data_path="scale", frame=frame)


def _build_thin_mist_volume(col: bpy.types.Collection) -> bpy.types.Object:
    """
    Large bounded low-density Volume Scatter domain providing subtle distance
    attenuation and soft streetlamp cones without cluttering the viewport box.
    """
    mat = bpy.data.materials.new("Mat_ThinAtmosphericMist")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    vol = nt.nodes.new("ShaderNodeVolumeScatter")
    vol.location = (100, 0)
    vol.inputs["Color"].default_value = (0.62, 0.72, 0.86, 1.0)
    vol.inputs["Density"].default_value = config.MIST_DENSITY
    vol.inputs["Anisotropy"].default_value = config.MIST_ANISOTROPY
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(86.0, 86.0, 32.0), verts=bm.verts)
    mesh = bpy.data.meshes.new("ThinMistDomain_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Atmosphere_ThinMistDomain", mesh)
    obj.location = (4.0, 6.0, 15.0)
    obj.data.materials.append(mat)
    obj.display_type = "WIRE"
    obj.hide_select = True
    col.objects.link(obj)
    return obj


def attach_rain_audio_to_sequencer(scene: bpy.types.Scene, wav_path: str) -> None:
    """Mount the synthesized stereo rainy-night WAV in Blender's VSE for synced playback."""
    if not wav_path or not os.path.exists(wav_path):
        return
    if scene.sequence_editor is None:
        scene.sequence_editor_create()
    seq = scene.sequence_editor
    # Remove any prior rain audio strip
    for s in list(seq.sequences_all):
        if s.name.startswith("RainyNightAudio"):
            seq.sequences.remove(s)
    strip = seq.sequences.new_sound(
        name="RainyNightAudio_Stereo",
        filepath=os.path.abspath(wav_path),
        channel=1,
        frame_start=config.FRAME_START,
    )
    strip.volume = 0.85
    scene.use_audio = True
    scene.sync_mode = "AUDIO_SYNC"


# ---------------------------------------------------------------------------
# Master Lighting, Fault Animation, Rain Audio & Dual Engine Setup
# ---------------------------------------------------------------------------
def build_lighting_and_atmosphere(
    scene: bpy.types.Scene,
    mats: Dict[str, bpy.types.Material],
    frustum,
    tube_positions: List[Tuple[str, Tuple[float, float, float]]],
    cooler_positions: List[Tuple[str, Tuple[float, float, float]]],
    res_light_sockets: List[Tuple[str, Tuple[float, float, float]]],
    street_accent_lights: List[Tuple[str, Tuple[float, float, float], Tuple[float, float, float], float]] = None,
) -> Tuple[bpy.types.Collection, Dict[str, Dict[int, float]]]:
    """Build all 5 lighting tiers, synced flicker bounce lights, animated rain/splashes & mist."""
    col = bpy.data.collections.new("Lighting_And_Atmosphere")
    scene.collection.children.link(col)

    # Tier 1: Overcast Starless Night Cloud Sky
    setup_overcast_night_world(scene)

    # Tier 2: Warm Amber Streetlamps (3 poles down the block for rich wet-road specular rhythm)
    lamp_specs = [
        ("Streetlamp_SideCorner",  (0.38, 6.10),  (-1.0, -0.25), config.STREETLAMP_POWER_W,        (math.radians(-10.0), math.radians(12.0), 0.0)),
        ("Streetlamp_FrontRight",  (11.6, 0.38),  (-0.35, -1.0), config.STREETLAMP_POWER_W * 0.96, (math.radians(12.0),  math.radians(-10.0), 0.0)),
        ("Streetlamp_EastBlock",   (22.5, 0.38),  (0.0, -1.0),   config.STREETLAMP_POWER_W * 0.82, (math.radians(10.0),  0.0, 0.0)),
    ]
    for lname, lxy, ldir, lpow, lrot in lamp_specs:
        lpos = _build_streetlamp_pole(col, lname, lxy, ldir, 6.20, mats)
        ld = bpy.data.lights.new("Light_" + lname, type="SPOT")
        ld.energy = lpow
        ld.color = (1.0, 0.72, 0.42)
        ld.spot_size = math.radians(126.0)
        ld.spot_blend = 0.58
        ld.shadow_soft_size = 0.32
        lo = bpy.data.objects.new("Light_" + lname, ld)
        lo.location = lpos
        lo.rotation_euler = lrot
        col.objects.link(lo)

    # Warm alley bulkhead lamp mounted above side-wall aged posters & delivery scooter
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
    bh_light.energy = 38.0
    bh_light.color = (1.0, 0.76, 0.48)
    bh_light.spot_size = math.radians(118.0)
    bh_light.spot_blend = 0.65
    bh_light.shadow_soft_size = 0.14
    bh_lobj = bpy.data.objects.new("Light_SideWallBulkhead", bh_light)
    bh_lobj.location = (config.BLDG_X0 - 0.22, 8.75, 2.86)
    bh_lobj.rotation_euler = (0.0, math.radians(-14.0), 0.0)
    col.objects.link(bh_lobj)

    # Street-block municipal accent bounce lights (disable visible_glossy so puddles reflect
    # ONLY the real physical shaped emissive lenses/displays with ZERO spherical orb artifacts!)
    if street_accent_lights:
        for aname, apos, acol, awatts in street_accent_lights:
            al = bpy.data.lights.new(aname, type="POINT")
            al.energy = awatts
            al.color = acol
            al.shadow_soft_size = 0.24
            ao = bpy.data.objects.new(aname, al)
            ao.location = apos
            ao.visible_glossy = False
            col.objects.link(ao)

    # Tier 3: Controlled Convenience Store Interior Ceiling Tubes & Cooler Strips
    fault_tube_light_data = None
    for idx, (tname, tpos) in enumerate(tube_positions):
        ldata = bpy.data.lights.new(tname, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = 1.18
        ldata.size_y = 0.26
        ldata.energy = config.STORE_TUBE_POWER_W
        ldata.color = (0.94, 0.99, 0.96)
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
        ldata.color = (0.85, 0.95, 1.0)
        lobj = bpy.data.objects.new(cname, ldata)
        lobj.location = cpos
        lobj.rotation_euler = (math.radians(65.0), 0.0, 0.0)
        col.objects.link(lobj)

    # Tier 4: Extremely Faint Recessed Residential Room Lights (like forgotten lamps)
    for rname, rpos in res_light_sockets:
        ldata = bpy.data.lights.new(rname, type="POINT")
        is_dist = "Distant" in rname
        ldata.energy = config.DISTANT_WINDOW_DIM_POWER_W if is_dist else config.RES_WINDOW_DIM_POWER_W
        ldata.color = (1.0, 0.72, 0.42)
        ldata.shadow_soft_size = 0.18
        lobj = bpy.data.objects.new(rname, ldata)
        lobj.location = rpos
        col.objects.link(lobj)

    # Tier 5: Physical Bounce Lights Synced to Fascia & Vertical Blade Lightboxes
    fascia_spill = bpy.data.lights.new("Light_FasciaSignSpill", type="AREA")
    fascia_spill.shape = "RECTANGLE"
    fascia_spill.size = 9.0
    fascia_spill.size_y = 0.48
    fascia_spill.energy = 38.0
    fascia_spill.color = (0.90, 0.97, 0.92)
    fs_obj = bpy.data.objects.new("Light_FasciaSignSpill", fascia_spill)
    fs_obj.location = (config.BLDG_X0 + 5.2, config.BLDG_Y0 - config.CANOPY_DEPTH - 0.14, config.CANOPY_Z + 0.34)
    fs_obj.rotation_euler = (math.radians(82.0), 0.0, 0.0)
    fs_obj.visible_glossy = False
    col.objects.link(fs_obj)

    blade_spill = bpy.data.lights.new("Light_BladeSign_Flicker", type="POINT")
    blade_spill.energy = config.BLADE_SIGN_LIGHT_W
    blade_spill.color = (1.0, 0.48, 0.34)
    blade_spill.shadow_soft_size = 0.35
    bs_obj = bpy.data.objects.new("Light_BladeSign_Flicker", blade_spill)
    bs_obj.location = (config.BLDG_X0 - 0.85, config.BLDG_Y0 + 0.10, config.Z_F2_FLOOR + 1.65)
    bs_obj.visible_glossy = False
    col.objects.link(bs_obj)

    # -----------------------------------------------------------------------
    # INDEPENDENT NON-PERIODIC LIGHT FAULT ANIMATION CURVES
    # -----------------------------------------------------------------------
    fault_curves: Dict[str, Dict[int, float]] = {}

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
        {f: 38.0 * (v / max(1e-4, config.SIGN_EMISSION_STRENGTH)) for f, v in curve_fascia.items()},
    )

    curve_blade = generate_aperiodic_fault_curve(
        config.FAULT_SEED_BLADE, config.FRAME_START, config.FRAME_END,
        config.BLADE_SIGN_EMISSION_STRENGTH, mode="erratic_blade"
    )
    fault_curves["blade_lightbox"] = curve_blade
    blade_bsdf = mats["sign_blade"].node_tree.nodes.get("LightboxBSDF")
    if blade_bsdf:
        _keyframe_socket(blade_bsdf.inputs["Emission Strength"], curve_blade)
    _keyframe_light_energy(
        blade_spill,
        {f: config.BLADE_SIGN_LIGHT_W * (v / max(1e-4, config.BLADE_SIGN_EMISSION_STRENGTH)) for f, v in curve_blade.items()},
    )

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
                {f: 3.8 * (v / max(1e-4, config.STORE_TUBE_POWER_W)) for f, v in curve_tube.items()},
            )
            break

    # -----------------------------------------------------------------------
    # Animated Falling Rain Streaks, Pulsing Splash Crowns & Thin Mist
    # -----------------------------------------------------------------------
    _build_rain_and_splashes(col, mats, frustum)
    _build_thin_mist_volume(col)

    # -----------------------------------------------------------------------
    # Dual-Mode Render Setup (Cycles Primary + EEVEE Real-Time Walk Ready!)
    # -----------------------------------------------------------------------
    try:
        scene.eevee.use_ssr = True
        scene.eevee.use_ssr_refraction = True
        scene.eevee.use_bloom = True
        scene.eevee.bloom_intensity = 0.035
        scene.eevee.bloom_threshold = 1.4
    except Exception:
        pass

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_direct = 10.0
    scene.cycles.sample_clamp_indirect = 3.0

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.65
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    return col, fault_curves
