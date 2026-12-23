"""
Physically calibrated Blender 4.x PBR material library.

Priority order strictly enforced:
  1. Physically accurate base material (calibrated dielectric/metal albedo, IOR,
     real-world metric texture scale in meters).
  2. Secondary weathering, rain dampness, grime, and micro-wear layered ON TOP
     without masking or faking the underlying material.
"""

import os
from typing import Dict, Tuple

import bpy


def _new_mat(name: str) -> Tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node, bpy.types.Node]:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (350, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf, out


def _world_coord(nt: bpy.types.NodeTree, loc=(-900, 0)):
    """Use Object coordinates (with scale 1.0 = 1m) for exact metric procedural scales."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = loc
    return tc.outputs["Object"]


def _load_image(path: str, colorspace: str = "sRGB") -> bpy.types.Image:
    abs_path = os.path.abspath(path)
    img = bpy.data.images.load(abs_path, check_existing=True)
    img.colorspace_settings.name = colorspace
    try:
        img.pack()
    except Exception:
        pass
    return img


def build_wet_asphalt() -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat("Mat_WetAsphalt")
    coord = _world_coord(nt)

    # Fine 8-12mm crushed aggregate + medium compaction grain
    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.location = (-600, 200)
    n_fine.inputs["Scale"].default_value = 90.0
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.inputs["Roughness"].default_value = 0.72
    nt.links.new(coord, n_fine.inputs["Vector"])

    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.location = (-600, -20)
    n_med.inputs["Scale"].default_value = 18.0
    n_med.inputs["Detail"].default_value = 5.0
    nt.links.new(coord, n_med.inputs["Vector"])

    # Macro dampness / wheel-track variation (~2.5m scale)
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-600, -250)
    n_macro.inputs["Scale"].default_value = 0.42
    n_macro.inputs["Detail"].default_value = 3.5
    nt.links.new(coord, n_macro.inputs["Vector"])

    # Base calibrated asphalt color (4.5% - 8% linear reflectance, NEVER dead black)
    ramp_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_col.location = (-280, 220)
    ramp_col.color_ramp.elements[0].position = 0.25
    ramp_col.color_ramp.elements[0].color = (0.042, 0.045, 0.050, 1.0)
    ramp_col.color_ramp.elements[1].position = 0.78
    ramp_col.color_ramp.elements[1].color = (0.095, 0.098, 0.104, 1.0)
    nt.links.new(n_fine.outputs["Fac"], ramp_col.inputs["Fac"])

    # Secondary damp darkening: wet areas absorb slightly more light (factor 0.72..1.0)
    map_damp = nt.nodes.new("ShaderNodeMapRange")
    map_damp.location = (-280, -180)
    map_damp.inputs["From Min"].default_value = 0.30
    map_damp.inputs["From Max"].default_value = 0.72
    map_damp.inputs["To Min"].default_value = 0.74
    map_damp.inputs["To Max"].default_value = 1.00
    nt.links.new(n_macro.outputs["Fac"], map_damp.inputs["Value"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.blend_type = "MULTIPLY"
    mix_col.location = (20, 200)
    mix_col.inputs["Factor"].default_value = 1.0
    nt.links.new(ramp_col.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(map_damp.outputs["Result"], mix_col.inputs["B"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Wet asphalt roughness (0.14 wet sheen -> 0.44 semi-damp aggregate)
    map_rough = nt.nodes.new("ShaderNodeMapRange")
    map_rough.location = (-40, -120)
    map_rough.inputs["From Min"].default_value = 0.28
    map_rough.inputs["From Max"].default_value = 0.72
    map_rough.inputs["To Min"].default_value = 0.14
    map_rough.inputs["To Max"].default_value = 0.44
    nt.links.new(n_macro.outputs["Fac"], map_rough.inputs["Value"])
    nt.links.new(map_rough.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["IOR"].default_value = 1.50
    bsdf.inputs["Specular IOR Level"].default_value = 0.58
    bsdf.inputs["Coat Weight"].default_value = 0.45
    bsdf.inputs["Coat Roughness"].default_value = 0.08

    # Metric aggregate bump
    mix_bump = nt.nodes.new("ShaderNodeMath")
    mix_bump.operation = "MULTIPLY_ADD"
    mix_bump.location = (-220, -340)
    mix_bump.inputs[1].default_value = 0.65
    nt.links.new(n_fine.outputs["Fac"], mix_bump.inputs[0])
    nt.links.new(n_med.outputs["Fac"], mix_bump.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (80, -300)
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(mix_bump.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_crosswalk_paint() -> bpy.types.Material:
    """
    Multi-scale weathered thermoplastic road paint with HARD THRESHOLD alpha split:
    - Macro (~3m): regional tire-track lane wear
    - Meso (~25cm): edge peeling & chipped missing patches
    - Micro (~2-4cm): surface cracks & grime specks
    Cut cleanly with Math GREATER_THAN (NO soft linear alpha stretch).
    """
    mat, nt, bsdf, _ = _new_mat("Mat_CrosswalkPaint")
    coord = _world_coord(nt)
    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-900, -280)

    # 1. MACRO regional wear (~3.0m)
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-640, 320)
    n_macro.inputs["Scale"].default_value = 0.38
    n_macro.inputs["Detail"].default_value = 3.0
    nt.links.new(coord, n_macro.inputs["Vector"])

    # 2. MESO edge flaking & chipped cutouts (~0.25m)
    n_meso = nt.nodes.new("ShaderNodeTexNoise")
    n_meso.location = (-640, 80)
    n_meso.inputs["Scale"].default_value = 4.2
    n_meso.inputs["Detail"].default_value = 7.0
    n_meso.inputs["Roughness"].default_value = 0.68
    nt.links.new(coord, n_meso.inputs["Vector"])

    # 3. MICRO cracks (Voronoi Distance-to-Edge at ~3.5cm)
    v_cracks = nt.nodes.new("ShaderNodeTexVoronoi")
    v_cracks.feature = "DISTANCE_TO_EDGE"
    v_cracks.location = (-640, -160)
    v_cracks.inputs["Scale"].default_value = 26.0
    nt.links.new(coord, v_cracks.inputs["Vector"])

    # UV edge bias so edges flake/chip more than stripe core
    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_uv.location = (-680, -380)
    nt.links.new(uv.outputs["UV"], sep_uv.inputs["Vector"])

    # Distance from nearest UV edge (0 at border, 0.5 at center)
    sub_x = nt.nodes.new("ShaderNodeMath")
    sub_x.operation = "SUBTRACT"
    sub_x.inputs[0].default_value = 1.0
    nt.links.new(sep_uv.outputs["X"], sub_x.inputs[1])
    min_x = nt.nodes.new("ShaderNodeMath")
    min_x.operation = "MINIMUM"
    nt.links.new(sep_uv.outputs["X"], min_x.inputs[0])
    nt.links.new(sub_x.outputs["Value"], min_x.inputs[1])

    sub_y = nt.nodes.new("ShaderNodeMath")
    sub_y.operation = "SUBTRACT"
    sub_y.inputs[0].default_value = 1.0
    nt.links.new(sep_uv.outputs["Y"], sub_y.inputs[1])
    min_y = nt.nodes.new("ShaderNodeMath")
    min_y.operation = "MINIMUM"
    nt.links.new(sep_uv.outputs["Y"], min_y.inputs[0])
    nt.links.new(sub_y.outputs["Value"], min_y.inputs[1])

    edge_dist = nt.nodes.new("ShaderNodeMath")
    edge_dist.operation = "MINIMUM"
    nt.links.new(min_x.outputs["Value"], edge_dist.inputs[0])
    nt.links.new(min_y.outputs["Value"], edge_dist.inputs[1])

    edge_boost = nt.nodes.new("ShaderNodeMapRange")
    edge_boost.location = (-360, -380)
    edge_boost.inputs["From Min"].default_value = 0.0
    edge_boost.inputs["From Max"].default_value = 0.14
    edge_boost.inputs["To Min"].default_value = -0.18
    edge_boost.inputs["To Max"].default_value = 0.12
    nt.links.new(edge_dist.outputs["Value"], edge_boost.inputs["Value"])

    # Combine Macro (0.45) + Meso (0.55) + Edge bias
    w_macro = nt.nodes.new("ShaderNodeMath")
    w_macro.operation = "MULTIPLY"
    w_macro.inputs[1].default_value = 0.45
    nt.links.new(n_macro.outputs["Fac"], w_macro.inputs[0])

    w_meso = nt.nodes.new("ShaderNodeMath")
    w_meso.operation = "MULTIPLY"
    w_meso.inputs[1].default_value = 0.55
    nt.links.new(n_meso.outputs["Fac"], w_meso.inputs[0])

    sum_mm = nt.nodes.new("ShaderNodeMath")
    sum_mm.operation = "ADD"
    nt.links.new(w_macro.outputs["Value"], sum_mm.inputs[0])
    nt.links.new(w_meso.outputs["Value"], sum_mm.inputs[1])

    wear_field = nt.nodes.new("ShaderNodeMath")
    wear_field.operation = "ADD"
    nt.links.new(sum_mm.outputs["Value"], wear_field.inputs[0])
    nt.links.new(edge_boost.outputs["Result"], wear_field.inputs[1])

    # Hard-threshold micro crack cutout (crack < 0.035 removes paint)
    crack_keep = nt.nodes.new("ShaderNodeMath")
    crack_keep.operation = "GREATER_THAN"
    crack_keep.location = (-280, -160)
    crack_keep.inputs[1].default_value = 0.035
    nt.links.new(v_cracks.outputs["Distance"], crack_keep.inputs[0])

    # HARD THRESHOLD CUTOFF (no linear alpha stretching!)
    hard_cut = nt.nodes.new("ShaderNodeMath")
    hard_cut.operation = "GREATER_THAN"
    hard_cut.location = (-120, 60)
    hard_cut.inputs[1].default_value = 0.43
    nt.links.new(wear_field.outputs["Value"], hard_cut.inputs[0])

    final_alpha = nt.nodes.new("ShaderNodeMath")
    final_alpha.operation = "MULTIPLY"
    final_alpha.location = (80, 20)
    nt.links.new(hard_cut.outputs["Value"], final_alpha.inputs[0])
    nt.links.new(crack_keep.outputs["Value"], final_alpha.inputs[1])
    nt.links.new(final_alpha.outputs["Value"], bsdf.inputs["Alpha"])

    # Physical thermoplastic off-white paint + secondary tire grime overlay
    n_grime = nt.nodes.new("ShaderNodeTexNoise")
    n_grime.location = (-400, 420)
    n_grime.inputs["Scale"].default_value = 14.0
    n_grime.inputs["Detail"].default_value = 6.0
    nt.links.new(coord, n_grime.inputs["Vector"])

    ramp_paint = nt.nodes.new("ShaderNodeValToRGB")
    ramp_paint.location = (-60, 320)
    ramp_paint.color_ramp.elements[0].position = 0.26
    ramp_paint.color_ramp.elements[0].color = (0.36, 0.35, 0.32, 1.0)  # Tire-scuffed dirty paint
    ramp_paint.color_ramp.elements[1].position = 0.72
    ramp_paint.color_ramp.elements[1].color = (0.72, 0.70, 0.64, 1.0)  # Aged road paint white
    nt.links.new(n_grime.outputs["Fac"], ramp_paint.inputs["Fac"])
    nt.links.new(ramp_paint.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.30
    bsdf.inputs["IOR"].default_value = 1.50
    bsdf.inputs["Coat Weight"].default_value = 0.42
    bsdf.inputs["Coat Roughness"].default_value = 0.10

    # Subtle paint bead & crack bump
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (120, -240)
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(n_grime.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_puddle_water() -> bpy.types.Material:
    """
    Physically accurate thin-film transparent rainwater puddle sheet (IOR 1.333):
    Uses exact Fresnel (IOR=1.333) mixing Transparent BSDF (so underlying asphalt
    and crosswalk paint transmit cleanly with ZERO single-sided TIR black artifacts)
    and crisp Glossy BSDF (Roughness 0.018) with raindrop concentric ripple normals
    so grazing angles mirror the convenience store lights and streetlamp cleanly.
    """
    mat, nt, _, out = _new_mat("Mat_PuddleWater")
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    coord = _world_coord(nt, loc=(-940, -180))

    # Raindrop impact ripples using Voronoi F1 concentric wave modulation
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-680, -200)
    vor.inputs["Scale"].default_value = 4.2
    nt.links.new(coord, vor.inputs["Vector"])

    mul_freq = nt.nodes.new("ShaderNodeMath")
    mul_freq.operation = "MULTIPLY"
    mul_freq.location = (-460, -140)
    mul_freq.inputs[1].default_value = 34.0
    nt.links.new(vor.outputs["Distance"], mul_freq.inputs[0])

    sine = nt.nodes.new("ShaderNodeMath")
    sine.operation = "SINE"
    sine.location = (-280, -140)
    nt.links.new(mul_freq.outputs["Value"], sine.inputs[0])

    falloff = nt.nodes.new("ShaderNodeMapRange")
    falloff.location = (-460, -320)
    falloff.inputs["From Min"].default_value = 0.02
    falloff.inputs["From Max"].default_value = 0.42
    falloff.inputs["To Min"].default_value = 1.0
    falloff.inputs["To Max"].default_value = 0.0
    nt.links.new(vor.outputs["Distance"], falloff.inputs["Value"])

    ripple = nt.nodes.new("ShaderNodeMath")
    ripple.operation = "MULTIPLY"
    ripple.location = (-100, -220)
    nt.links.new(sine.outputs["Value"], ripple.inputs[0])
    nt.links.new(falloff.outputs["Result"], ripple.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (80, -220)
    bump.inputs["Strength"].default_value = 0.075
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(ripple.outputs["Value"], bump.inputs["Height"])

    # Physical water Fresnel (IOR = 1.333)
    fresnel = nt.nodes.new("ShaderNodeFresnel")
    fresnel.location = (240, 220)
    fresnel.inputs["IOR"].default_value = 1.333
    nt.links.new(bump.outputs["Normal"], fresnel.inputs["Normal"])

    # Slight rainwater absorption tint (still 90% clear so asphalt/paint show right through!)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (240, 40)
    transp.inputs["Color"].default_value = (0.88, 0.91, 0.93, 1.0)

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.location = (240, -140)
    glossy.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    glossy.inputs["Roughness"].default_value = 0.018
    nt.links.new(bump.outputs["Normal"], glossy.inputs["Normal"])

    mix_water = nt.nodes.new("ShaderNodeMixShader")
    mix_water.location = (460, 40)
    nt.links.new(fresnel.outputs["Fac"], mix_water.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_water.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_water.inputs[2])

    # Shadow rays pass cleanly through thin water onto wet asphalt/crosswalk beneath
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (420, 260)
    transp_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp_sh.location = (460, -160)
    transp_sh.inputs["Color"].default_value = (0.96, 0.97, 0.98, 1.0)

    mix_final = nt.nodes.new("ShaderNodeMixShader")
    mix_final.location = (620, 40)
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_final.inputs["Fac"])
    nt.links.new(mix_water.outputs["Shader"], mix_final.inputs[1])
    nt.links.new(transp_sh.outputs["BSDF"], mix_final.inputs[2])
    nt.links.new(mix_final.outputs["Shader"], out.inputs["Surface"])

    mat["phys_type"] = "transparent_water"
    mat["ior"] = 1.333
    return mat


def build_architectural_glass(name: str, rain_streaks: bool = True) -> bpy.types.Material:
    """
    TRUE architectural glass (IOR 1.52):
    Combines physical Fresnel (IOR 1.52) reflection + Refraction/Transparent
    transmission with subtle vertical raindrop streak normals. Uses clean shadow
    & diffuse ray pass-through so the 946 convenience store interior goods read
    crystal-clear through the wet glass without caustic fireflies.
    """
    mat, nt, _, out = _new_mat(name)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (800, 0)
    coord = _world_coord(nt, loc=(-940, -140))

    normal_out = None
    rough_out = None
    if rain_streaks:
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.location = (-720, -140)
        mapping.inputs["Scale"].default_value = (26.0, 26.0, 3.0)
        nt.links.new(coord, mapping.inputs["Vector"])

        n_rain = nt.nodes.new("ShaderNodeTexNoise")
        n_rain.location = (-480, -140)
        n_rain.inputs["Scale"].default_value = 1.6
        n_rain.inputs["Detail"].default_value = 5.0
        nt.links.new(mapping.outputs["Vector"], n_rain.inputs["Vector"])

        map_r = nt.nodes.new("ShaderNodeMapRange")
        map_r.location = (-200, -80)
        map_r.inputs["From Min"].default_value = 0.48
        map_r.inputs["From Max"].default_value = 0.74
        map_r.inputs["To Min"].default_value = 0.015
        map_r.inputs["To Max"].default_value = 0.065
        nt.links.new(n_rain.outputs["Fac"], map_r.inputs["Value"])
        rough_out = map_r.outputs["Result"]

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-20, -240)
        bump.inputs["Strength"].default_value = 0.04
        bump.inputs["Distance"].default_value = 0.0015
        nt.links.new(n_rain.outputs["Fac"], bump.inputs["Height"])
        normal_out = bump.outputs["Normal"]

    # Fresnel reflection (IOR = 1.52) + subtle iron-green glass transmission
    fresnel = nt.nodes.new("ShaderNodeFresnel")
    fresnel.location = (220, 220)
    fresnel.inputs["IOR"].default_value = 1.52
    if normal_out:
        nt.links.new(normal_out, fresnel.inputs["Normal"])

    # Scale Fresnel slightly so double-pane solid glass doesn't double-reflect harshly
    fres_scale = nt.nodes.new("ShaderNodeMath")
    fres_scale.operation = "MULTIPLY"
    fres_scale.location = (380, 220)
    fres_scale.inputs[1].default_value = 0.72
    nt.links.new(fresnel.outputs["Fac"], fres_scale.inputs[0])

    refract = nt.nodes.new("ShaderNodeBsdfRefraction")
    refract.location = (220, 40)
    refract.inputs["Color"].default_value = (0.94, 0.98, 0.97, 1.0)
    refract.inputs["IOR"].default_value = 1.52
    refract.inputs["Roughness"].default_value = 0.015
    if normal_out:
        nt.links.new(normal_out, refract.inputs["Normal"])

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.location = (220, -140)
    glossy.inputs["Color"].default_value = (0.96, 0.99, 0.98, 1.0)
    if rough_out:
        nt.links.new(rough_out, glossy.inputs["Roughness"])
    else:
        glossy.inputs["Roughness"].default_value = 0.02
    if normal_out:
        nt.links.new(normal_out, glossy.inputs["Normal"])

    mix_glass = nt.nodes.new("ShaderNodeMixShader")
    mix_glass.location = (500, 40)
    nt.links.new(fres_scale.outputs["Value"], mix_glass.inputs["Fac"])
    nt.links.new(refract.outputs["BSDF"], mix_glass.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_glass.inputs[2])

    # Clean pass-through for shadow & diffuse indirect rays (eliminates interior fireflies while
    # preserving 100% real refraction & Fresnel reflection on camera and specular rays!)
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (220, 380)
    bypass = nt.nodes.new("ShaderNodeMath")
    bypass.operation = "MAXIMUM"
    bypass.location = (440, 360)
    nt.links.new(lp.outputs["Is Shadow Ray"], bypass.inputs[0])
    nt.links.new(lp.outputs["Is Diffuse Ray"], bypass.inputs[1])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (500, -160)
    transp.inputs["Color"].default_value = (0.95, 0.98, 0.97, 1.0)

    mix_final = nt.nodes.new("ShaderNodeMixShader")
    mix_final.location = (660, 40)
    nt.links.new(bypass.outputs["Value"], mix_final.inputs["Fac"])
    nt.links.new(mix_glass.outputs["Shader"], mix_final.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_final.inputs[2])
    nt.links.new(mix_final.outputs["Shader"], out.inputs["Surface"])

    mat["phys_type"] = "true_glass"
    mat["ior"] = 1.52
    return mat


def build_sidewalk_pavers() -> bpy.types.Material:
    """Real-scale 0.30m x 0.30m concrete sidewalk tiles with 6mm joints & rain sheen."""
    mat, nt, bsdf, _ = _new_mat("Mat_SidewalkPavers")
    coord = _world_coord(nt)

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-560, 160)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.30
    brick.inputs["Row Height"].default_value = 0.30
    brick.inputs["Mortar Size"].default_value = 0.006
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Color1"].default_value = (0.18, 0.185, 0.185, 1.0)
    brick.inputs["Color2"].default_value = (0.24, 0.24, 0.235, 1.0)
    brick.inputs["Mortar"].default_value = (0.045, 0.048, 0.045, 1.0)
    nt.links.new(coord, brick.inputs["Vector"])

    # Concrete fine grain + damp patch overlay
    n_damp = nt.nodes.new("ShaderNodeTexNoise")
    n_damp.location = (-560, -160)
    n_damp.inputs["Scale"].default_value = 0.75
    n_damp.inputs["Detail"].default_value = 4.0
    nt.links.new(coord, n_damp.inputs["Vector"])

    n_grain = nt.nodes.new("ShaderNodeTexNoise")
    n_grain.location = (-560, -340)
    n_grain.inputs["Scale"].default_value = 55.0
    n_grain.inputs["Detail"].default_value = 6.0
    nt.links.new(coord, n_grain.inputs["Vector"])

    map_damp = nt.nodes.new("ShaderNodeMapRange")
    map_damp.location = (-260, -120)
    map_damp.inputs["From Min"].default_value = 0.30
    map_damp.inputs["From Max"].default_value = 0.70
    map_damp.inputs["To Min"].default_value = 0.72
    map_damp.inputs["To Max"].default_value = 1.0
    nt.links.new(n_damp.outputs["Fac"], map_damp.inputs["Value"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.blend_type = "MULTIPLY"
    mix_c.location = (20, 140)
    mix_c.inputs["Factor"].default_value = 1.0
    nt.links.new(brick.outputs["Color"], mix_c.inputs["A"])
    nt.links.new(map_damp.outputs["Result"], mix_c.inputs["B"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (20, -100)
    map_r.inputs["From Min"].default_value = 0.30
    map_r.inputs["From Max"].default_value = 0.72
    map_r.inputs["To Min"].default_value = 0.20
    map_r.inputs["To Max"].default_value = 0.50
    nt.links.new(n_damp.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.12

    mix_h = nt.nodes.new("ShaderNodeMath")
    mix_h.operation = "MULTIPLY_ADD"
    mix_h.location = (-180, -320)
    mix_h.inputs[1].default_value = 0.75
    nt.links.new(brick.outputs["Fac"], mix_h.inputs[0])
    nt.links.new(n_grain.outputs["Fac"], mix_h.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (100, -280)
    bump.inputs["Strength"].default_value = 0.38
    bump.inputs["Distance"].default_value = 0.005
    nt.links.new(mix_h.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_granite_curb() -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat("Mat_GraniteCurb")
    coord = _world_coord(nt)

    n_speck = nt.nodes.new("ShaderNodeTexNoise")
    n_speck.location = (-560, 140)
    n_speck.inputs["Scale"].default_value = 160.0
    n_speck.inputs["Detail"].default_value = 8.0
    nt.links.new(coord, n_speck.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-260, 140)
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.14, 0.145, 0.15, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.28, 0.285, 0.29, 1.0)
    nt.links.new(n_speck.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Coat Weight"].default_value = 0.42
    bsdf.inputs["Coat Roughness"].default_value = 0.10

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (80, -180)
    bump.inputs["Strength"].default_value = 0.26
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n_speck.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_tactile_paving() -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat("Mat_TactileYellow")
    coord = _world_coord(nt)

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = (-500, 100)
    n.inputs["Scale"].default_value = 12.0
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(coord, n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-220, 100)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.34, 0.25, 0.075, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.50, 0.37, 0.11, 1.0)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Coat Weight"].default_value = 0.38
    bsdf.inputs["Coat Roughness"].default_value = 0.12
    return mat


def build_residential_tiles() -> bpy.types.Material:
    """
    Upper-floor residential exterior ceramic mosaic/brick tiles:
    Exact real-world 0.24m x 0.06m running bond with 6mm recessed mortar joints,
    plus secondary vertical rain-streak weathering layered on top.
    """
    mat, nt, bsdf, _ = _new_mat("Mat_ResidentialTiles")
    coord = _world_coord(nt)

    # Project (X+Y) horizontally and Z vertically so Brick Texture aligns on BOTH Front & Side walls!
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-860, 120)
    nt.links.new(coord, sep.inputs["Vector"])

    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    add_xy.location = (-680, 180)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-500, 140)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-300, 180)
    brick.offset = 0.5
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.24
    brick.inputs["Row Height"].default_value = 0.06
    brick.inputs["Mortar Size"].default_value = 0.0055
    brick.inputs["Mortar Smooth"].default_value = 0.12
    brick.inputs["Color1"].default_value = (0.39, 0.36, 0.31, 1.0)
    brick.inputs["Color2"].default_value = (0.49, 0.45, 0.39, 1.0)
    brick.inputs["Mortar"].default_value = (0.14, 0.135, 0.125, 1.0)
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])

    # Secondary vertical rain-stain weathering (layered ON TOP of physical ceramic tile)
    map_streak = nt.nodes.new("ShaderNodeMapping")
    map_streak.location = (-660, -180)
    map_streak.inputs["Scale"].default_value = (2.8, 2.8, 0.35)
    nt.links.new(coord, map_streak.inputs["Vector"])

    n_streak = nt.nodes.new("ShaderNodeTexNoise")
    n_streak.location = (-440, -180)
    n_streak.inputs["Scale"].default_value = 1.6
    n_streak.inputs["Detail"].default_value = 5.0
    nt.links.new(map_streak.outputs["Vector"], n_streak.inputs["Vector"])

    streak_darken = nt.nodes.new("ShaderNodeMapRange")
    streak_darken.location = (-200, -180)
    streak_darken.inputs["From Min"].default_value = 0.40
    streak_darken.inputs["From Max"].default_value = 0.78
    streak_darken.inputs["To Min"].default_value = 0.72
    streak_darken.inputs["To Max"].default_value = 1.0
    nt.links.new(n_streak.outputs["Fac"], streak_darken.inputs["Value"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.blend_type = "MULTIPLY"
    mix_col.location = (60, 180)
    mix_col.inputs["Factor"].default_value = 0.85
    nt.links.new(brick.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(streak_darken.outputs["Result"], mix_col.inputs["B"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Glazed ceramic tile (roughness ~0.26) vs matte mortar (~0.80)
    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (40, -60)
    map_r.inputs["From Min"].default_value = 0.0
    map_r.inputs["From Max"].default_value = 1.0
    map_r.inputs["To Min"].default_value = 0.78
    map_r.inputs["To Max"].default_value = 0.26
    nt.links.new(brick.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (120, -260)
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.005
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_ground_commercial_stone() -> bpy.types.Material:
    """Ground-floor commercial matte dark honed granite cladding (0.60m x 0.40m panels)."""
    mat, nt, bsdf, _ = _new_mat("Mat_CommercialStone")
    coord = _world_coord(nt)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-840, 120)
    nt.links.new(coord, sep.inputs["Vector"])

    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    add_xy.location = (-660, 180)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-480, 140)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-260, 160)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.60
    brick.inputs["Row Height"].default_value = 0.40
    brick.inputs["Mortar Size"].default_value = 0.005
    brick.inputs["Color1"].default_value = (0.125, 0.132, 0.138, 1.0)
    brick.inputs["Color2"].default_value = (0.155, 0.162, 0.168, 1.0)
    brick.inputs["Mortar"].default_value = (0.045, 0.048, 0.050, 1.0)
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])

    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.12

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (100, -180)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_concrete_trim(name: str = "Mat_ConcreteTrim", tint=(0.25, 0.255, 0.25)) -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat(name)
    coord = _world_coord(nt)

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = (-520, 120)
    n.inputs["Scale"].default_value = 16.0
    n.inputs["Detail"].default_value = 6.0
    nt.links.new(coord, n.inputs["Vector"])

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.location = (-520, -120)
    n_macro.inputs["Scale"].default_value = 1.4
    n_macro.inputs["Detail"].default_value = 4.0
    nt.links.new(coord, n_macro.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-220, 120)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (tint[0] * 0.72, tint[1] * 0.72, tint[2] * 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (tint[0] * 1.12, tint[1] * 1.12, tint[2] * 1.12, 1.0)
    nt.links.new(n_macro.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.56
    bsdf.inputs["Coat Weight"].default_value = 0.18
    bsdf.inputs["Coat Roughness"].default_value = 0.22

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (80, -160)
    bump.inputs["Strength"].default_value = 0.24
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_metal(
    name: str,
    base_color=(0.14, 0.15, 0.16),
    metallic=0.92,
    roughness_min=0.22,
    roughness_max=0.42,
) -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat(name)
    coord = _world_coord(nt)

    # Directional fine micro-scratches (real metric ~1-8cm)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-680, -80)
    mapping.inputs["Scale"].default_value = (38.0, 6.0, 38.0)
    nt.links.new(coord, mapping.inputs["Vector"])

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = (-440, -80)
    n.inputs["Scale"].default_value = 1.8
    n.inputs["Detail"].default_value = 6.0
    nt.links.new(mapping.outputs["Vector"], n.inputs["Vector"])

    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.location = (-140, -80)
    map_r.inputs["From Min"].default_value = 0.25
    map_r.inputs["From Max"].default_value = 0.75
    map_r.inputs["To Min"].default_value = roughness_min
    map_r.inputs["To Max"].default_value = roughness_max
    nt.links.new(n.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (100, -220)
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_simple_pbr(
    name: str,
    color=(0.5, 0.5, 0.5),
    roughness=0.5,
    metallic=0.0,
    coat=0.0,
    emission_color=None,
    emission_strength=0.0,
) -> bpy.types.Material:
    mat, _, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Coat Weight"].default_value = coat
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def build_store_floor_tile() -> bpy.types.Material:
    """0.60m x 0.60m light warm ceramic interior floor tiles reflecting store tubes."""
    mat, nt, bsdf, _ = _new_mat("Mat_StoreFloorTile")
    coord = _world_coord(nt)

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-460, 120)
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 0.60
    brick.inputs["Row Height"].default_value = 0.60
    brick.inputs["Mortar Size"].default_value = 0.004
    brick.inputs["Color1"].default_value = (0.64, 0.62, 0.58, 1.0)
    brick.inputs["Color2"].default_value = (0.68, 0.66, 0.62, 1.0)
    brick.inputs["Mortar"].default_value = (0.28, 0.27, 0.26, 1.0)
    nt.links.new(coord, brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.14

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (80, -160)
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_lightbox_material(name: str, image_path: str, emission_strength: float) -> bpy.types.Material:
    """Translucent backlit acrylic signboard material with controllable emission node."""
    mat, nt, bsdf, _ = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-360, 120)
    tex.image = _load_image(image_path, "sRGB")

    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    bsdf.inputs["Roughness"].default_value = 0.24
    bsdf.inputs["Coat Weight"].default_value = 0.50
    bsdf.inputs["Coat Roughness"].default_value = 0.10

    # Tag the BSDF node name so lighting_atmosphere can keyframe its Emission Strength
    bsdf.name = "LightboxBSDF"
    return mat


def build_poster_material(name: str, image_path: str, laminated: bool = False) -> bpy.types.Material:
    """RGBA poster material with alpha-cut torn edges and aged paper/laminate finish."""
    mat, nt, bsdf, _ = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-380, 120)
    tex.image = _load_image(image_path, "sRGB")
    tex.extension = "CLIP"

    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])

    bsdf.inputs["Roughness"].default_value = 0.36 if laminated else 0.68
    bsdf.inputs["Coat Weight"].default_value = 0.42 if laminated else 0.12
    bsdf.inputs["Coat Roughness"].default_value = 0.20 if laminated else 0.35
    mat.blend_method = "CLIP"
    return mat


def build_image_pbr(name: str, image_path: str, roughness: float = 0.35, emission: float = 0.0) -> bpy.types.Material:
    mat, nt, bsdf, _ = _new_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-360, 120)
    tex.image = _load_image(image_path, "sRGB")
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    if emission > 0.0:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def build_rain_streak_material() -> bpy.types.Material:
    """Crisp translucent rain streak catching streetlamp & store light cleanly in both Cycles & EEVEE."""
    mat, nt, _, out = _new_mat("Mat_RainStreak")
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (680, 0)

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (80, 140)
    transp.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (60, -80)
    bsdf.inputs["Base Color"].default_value = (0.82, 0.89, 0.98, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Specular IOR Level"].default_value = 0.85
    bsdf.inputs["Emission Color"].default_value = (0.55, 0.68, 0.85, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.24

    mix_streak = nt.nodes.new("ShaderNodeMixShader")
    mix_streak.location = (360, 40)
    mix_streak.inputs["Fac"].default_value = 0.34
    nt.links.new(transp.outputs["BSDF"], mix_streak.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_streak.inputs[2])

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (120, 300)
    cam_or_gloss = nt.nodes.new("ShaderNodeMath")
    cam_or_gloss.operation = "MAXIMUM"
    cam_or_gloss.location = (340, 280)
    nt.links.new(lp.outputs["Is Camera Ray"], cam_or_gloss.inputs[0])
    nt.links.new(lp.outputs["Is Glossy Ray"], cam_or_gloss.inputs[1])

    mix_vis = nt.nodes.new("ShaderNodeMixShader")
    mix_vis.location = (530, 40)
    nt.links.new(cam_or_gloss.outputs["Value"], mix_vis.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_vis.inputs[1])
    nt.links.new(mix_streak.outputs["Shader"], mix_vis.inputs[2])
    nt.links.new(mix_vis.outputs["Shader"], out.inputs["Surface"])

    mat.blend_method = "BLEND"
    return mat


def build_splash_water_material() -> bpy.types.Material:
    """Delicate translucent water spray for micro ground splash crowns (never opaque white dots)."""
    mat, nt, _, out = _new_mat("Mat_SplashWater")
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (80, 120)
    transp.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (80, -80)
    bsdf.inputs["Base Color"].default_value = (0.78, 0.85, 0.94, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Specular IOR Level"].default_value = 0.75
    bsdf.inputs["Emission Color"].default_value = (0.50, 0.62, 0.78, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.06

    mix_s = nt.nodes.new("ShaderNodeMixShader")
    mix_s.location = (380, 40)
    mix_s.inputs["Fac"].default_value = 0.20
    nt.links.new(transp.outputs["BSDF"], mix_s.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_s.inputs[2])
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    mat.blend_method = "BLEND"
    return mat


def build_material_library(textures: Dict[str, str], config_mod) -> Dict[str, bpy.types.Material]:
    """Build and return the complete scene material dictionary."""
    mats: Dict[str, bpy.types.Material] = {}
    mats["wet_asphalt"] = build_wet_asphalt()
    mats["crosswalk_paint"] = build_crosswalk_paint()
    mats["crosswalk_paint"].blend_method = "CLIP"
    mats["puddle_water"] = build_puddle_water()
    mats["puddle_water"].blend_method = "BLEND"
    mats["granite_curb"] = build_granite_curb()
    mats["sidewalk_pavers"] = build_sidewalk_pavers()
    mats["tactile_yellow"] = build_tactile_paving()

    mats["commercial_stone"] = build_ground_commercial_stone()
    mats["plinth_granite"] = build_concrete_trim("Mat_PlinthGranite", tint=(0.14, 0.145, 0.15))
    mats["residential_tiles"] = build_residential_tiles()
    mats["concrete_trim"] = build_concrete_trim("Mat_ConcreteTrim", tint=(0.38, 0.385, 0.375))
    mats["roof_membrane"] = build_concrete_trim("Mat_RoofMembrane", tint=(0.16, 0.165, 0.17))
    mats["neighbor_stucco"] = build_concrete_trim("Mat_NeighborStucco", tint=(0.28, 0.29, 0.31))
    mats["neighbor_warm_stucco"] = build_concrete_trim("Mat_NeighborWarmStucco", tint=(0.34, 0.31, 0.27))
    mats["distant_facade"] = build_concrete_trim("Mat_DistantFacade", tint=(0.18, 0.20, 0.23))

    mats["anodized_alu"] = build_metal("Mat_AnodizedAlu", base_color=(0.15, 0.16, 0.17), metallic=0.90, roughness_min=0.22, roughness_max=0.38)
    mats["galv_steel"] = build_metal("Mat_GalvSteel", base_color=(0.55, 0.57, 0.59), metallic=0.92, roughness_min=0.26, roughness_max=0.45)
    mats["shutter_metal"] = build_metal("Mat_ShutterMetal", base_color=(0.34, 0.37, 0.40), metallic=0.72, roughness_min=0.34, roughness_max=0.56)
    mats["dark_iron"] = build_metal("Mat_DarkIron", base_color=(0.11, 0.115, 0.12), metallic=0.88, roughness_min=0.30, roughness_max=0.52)
    mats["pvc_pipe"] = build_simple_pbr("Mat_PVCPipe", color=(0.36, 0.37, 0.38), roughness=0.36, coat=0.25)

    mats["storefront_glass"] = build_architectural_glass("Mat_StorefrontGlass", rain_streaks=True)
    mats["storefront_glass"].blend_method = "BLEND"
    mats["residential_glass"] = build_architectural_glass("Mat_ResidentialGlass", rain_streaks=True)
    mats["residential_glass"].blend_method = "BLEND"

    # Street-block & urban furniture materials
    mats["tree_bark"] = build_concrete_trim("Mat_TreeBark", tint=(0.12, 0.10, 0.085))
    mats["tree_foliage"] = build_simple_pbr("Mat_TreeFoliage", color=(0.075, 0.125, 0.085), roughness=0.42, coat=0.35)
    mats["scooter_body"] = build_simple_pbr("Mat_ScooterBody", color=(0.10, 0.20, 0.36), roughness=0.22, metallic=0.35, coat=0.65)
    mats["traffic_red"] = build_simple_pbr(
        "Mat_TrafficRed", color=(0.95, 0.10, 0.06), roughness=0.15,
        emission_color=(1.0, 0.09, 0.05), emission_strength=6.5
    )
    mats["traffic_green"] = build_simple_pbr(
        "Mat_TrafficGreen", color=(0.08, 0.90, 0.40), roughness=0.15,
        emission_color=(0.08, 0.95, 0.42), emission_strength=4.5
    )
    mats["vending_glow"] = build_image_pbr("Mat_VendingGlow", textures["product_labels_atlas"], roughness=0.20, emission=1.45)

    # Neighbor closed-shop fascia signs (hardware & barber unlit closed; pharmacy very faint night green)
    mats["sign_neighbor_hardware"] = build_image_pbr("Mat_SignHardware", textures["sign_neighbor_hardware"], roughness=0.45, emission=0.0)
    mats["sign_neighbor_pharmacy"] = build_image_pbr("Mat_SignPharmacy", textures["sign_neighbor_pharmacy"], roughness=0.35, emission=0.38)
    mats["sign_neighbor_barber"] = build_image_pbr("Mat_SignBarber", textures["sign_neighbor_barber"], roughness=0.45, emission=0.0)

    # Interior materials
    mats["store_floor"] = build_store_floor_tile()
    mats["store_wall"] = build_simple_pbr("Mat_StoreWall", color=(0.76, 0.74, 0.70), roughness=0.58)
    mats["store_ceiling"] = build_simple_pbr("Mat_StoreCeiling", color=(0.78, 0.77, 0.75), roughness=0.72)
    mats["shelf_white"] = build_simple_pbr("Mat_ShelfWhite", color=(0.74, 0.74, 0.72), roughness=0.36, metallic=0.15)
    mats["shelf_accent"] = build_simple_pbr("Mat_ShelfAccent", color=(0.08, 0.30, 0.28), roughness=0.38)
    mats["counter_top"] = build_simple_pbr("Mat_CounterTop", color=(0.56, 0.54, 0.50), roughness=0.30, coat=0.25)
    mats["counter_wood"] = build_simple_pbr("Mat_CounterWood", color=(0.36, 0.24, 0.15), roughness=0.42)
    mats["pos_dark"] = build_simple_pbr("Mat_POSDark", color=(0.08, 0.085, 0.09), roughness=0.28)
    mats["pos_screen"] = build_simple_pbr(
        "Mat_POSScreen", color=(0.15, 0.35, 0.42), roughness=0.12,
        emission_color=(0.35, 0.65, 0.75), emission_strength=1.2
    )
    mats["cooler_body"] = build_metal("Mat_CoolerBody", base_color=(0.24, 0.26, 0.28), metallic=0.78, roughness_min=0.24, roughness_max=0.38)
    mats["tube_diffuser"] = build_simple_pbr(
        "Mat_TubeDiffuser", color=(0.95, 0.96, 0.94), roughness=0.25,
        emission_color=(0.95, 0.97, 0.92), emission_strength=3.8
    )
    mats["tube_diffuser_fault"] = build_simple_pbr(
        "Mat_TubeDiffuserFault", color=(0.95, 0.96, 0.94), roughness=0.25,
        emission_color=(0.95, 0.97, 0.92), emission_strength=3.8
    )
    mats["streetlamp_lens"] = build_simple_pbr(
        "Mat_StreetlampLens", color=(1.0, 0.85, 0.65), roughness=0.18,
        emission_color=(1.0, 0.74, 0.44), emission_strength=5.2
    )
    mats["res_room_wall"] = build_simple_pbr("Mat_ResRoomWall", color=(0.34, 0.32, 0.29), roughness=0.82)
    mats["res_curtain"] = build_simple_pbr("Mat_ResCurtain", color=(0.48, 0.44, 0.40), roughness=0.88)

    mats["product_atlas"] = build_image_pbr("Mat_ProductAtlas", textures["product_labels_atlas"], roughness=0.28)
    mats["menu_board"] = build_image_pbr("Mat_MenuBoard", textures["interior_menu_board"], roughness=0.26, emission=1.15)

    # Signage lightboxes
    mats["sign_fascia"] = build_lightbox_material(
        "Mat_SignFascia", textures["sign_fascia_main"], config_mod.SIGN_EMISSION_STRENGTH
    )
    mats["sign_blade"] = build_lightbox_material(
        "Mat_SignBlade", textures["sign_blade_vertical"], config_mod.BLADE_SIGN_EMISSION_STRENGTH
    )

    # Aged posters
    poster_meta = [
        ("poster_01_oden", True),
        ("poster_02_coffee", True),
        ("poster_03_rent", False),
        ("poster_04_locksmith", False),
        ("poster_05_hiring", False),
        ("poster_06_laundry", True),
    ]
    for key, lam in poster_meta:
        mats[key] = build_poster_material(f"Mat_{key}", textures[key], laminated=lam)

    mats["rain_streak"] = build_rain_streak_material()
    mats["splash_water"] = build_splash_water_material()
    return mats
