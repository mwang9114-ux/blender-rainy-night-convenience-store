"""
Automated scene & render quality auditor verifying every physical, architectural,
material, lighting, and atmospheric constraint from the specification.
"""

import json
import math
import os
from typing import Dict, List

import bpy
import numpy as np
from mathutils import Vector

import config


def _autocorrelation_max(series: List[float], min_lag: int = 3, max_lag: int = 45) -> float:
    arr = np.array(series, dtype=np.float64)
    arr = arr - np.mean(arr)
    denom = np.dot(arr, arr)
    if denom < 1e-12:
        return 0.0
    best = 0.0
    n = len(arr)
    for lag in range(min_lag, min(max_lag, n // 2)):
        corr = abs(float(np.dot(arr[:-lag], arr[lag:]) / denom))
        if corr > best:
            best = corr
    return best


def _cross_correlation(a: List[float], b: List[float]) -> float:
    xa = np.array(a, dtype=np.float64) - np.mean(a)
    xb = np.array(b, dtype=np.float64) - np.mean(b)
    denom = math.sqrt(float(np.dot(xa, xa) * np.dot(xb, xb)))
    if denom < 1e-12:
        return 0.0
    return abs(float(np.dot(xa, xb) / denom))


def run_scene_audit(
    scene: bpy.types.Scene,
    fault_curves: Dict[str, Dict[int, float]],
    frustum_report: dict,
    output_path: str,
) -> dict:
    """Audit geometry, materials, offsets, alignment, glass, puddles, and light faults."""
    checks: Dict[str, dict] = {}

    # 1. Multi-layer Street Ground Offset Check (must be 1..2mm between adjacent layers)
    layer_z: Dict[int, List[float]] = {}
    for obj in scene.objects:
        if "ground_layer" in obj and "elevation_m" in obj:
            layer_z.setdefault(int(obj["ground_layer"]), []).append(float(obj["elevation_m"]))

    z0 = layer_z.get(0, [0.0])[0]
    z1 = layer_z.get(1, [0.0])[0]
    z2 = layer_z.get(2, [0.0])[0]
    z4 = layer_z.get(4, [0.0])[0]
    z5 = layer_z.get(5, [0.0])[0]
    gap_01_mm = round((z1 - z0) * 1000.0, 3)
    gap_12_mm = round((z2 - z1) * 1000.0, 3)
    gap_45_mm = round((z5 - z4) * 1000.0, 3)
    checks["ground_layer_offsets"] = {
        "pass": (1.0 <= gap_01_mm <= 2.0) and (1.0 <= gap_12_mm <= 2.0) and (1.0 <= gap_45_mm <= 2.0),
        "asphalt_to_crosswalk_mm": gap_01_mm,
        "crosswalk_to_road_puddle_mm": gap_12_mm,
        "sidewalk_to_sidewalk_puddle_mm": gap_45_mm,
    }

    # 2. Poster Zero-Penetration Check (every vertex strictly outside host wall)
    poster_results = []
    all_posters_clear = True
    for obj in scene.objects:
        if obj.get("is_wall_poster"):
            axis = obj["poster_host_axis"]
            wcoord = float(obj["poster_wall_coord"])
            sign = float(obj["poster_outward_sign"])
            mw = obj.matrix_world
            clearances = []
            for v in obj.data.vertices:
                wp = mw @ v.co
                coord = wp.x if axis == "X" else wp.y
                clearances.append((coord - wcoord) * sign)
            min_mm = round(min(clearances) * 1000.0, 2)
            max_mm = round(max(clearances) * 1000.0, 2)
            ok = min_mm >= 3.5
            if not ok:
                all_posters_clear = False
            poster_results.append({"name": obj.name, "min_clearance_mm": min_mm, "max_curl_mm": max_mm, "pass": ok})

    checks["poster_zero_wall_penetration"] = {
        "pass": all_posters_clear and len(poster_results) >= 6,
        "poster_count": len(poster_results),
        "min_clearance_all_mm": min((p["min_clearance_mm"] for p in poster_results), default=0.0),
        "details": poster_results,
    }

    # 3. True Transmissive Glass & Transparent Water Audit
    glass_objs = [o for o in scene.objects if o.get("is_window_glass")]
    glass_ok = True
    for g in glass_objs:
        mat = g.data.materials[0] if g.data.materials else None
        if not mat or mat.get("phys_type") != "true_glass":
            glass_ok = False
    puddle_mat = bpy.data.materials.get("Mat_PuddleWater")
    puddle_ok = bool(puddle_mat and puddle_mat.get("phys_type") == "transparent_water")
    checks["true_glass_and_water"] = {
        "pass": glass_ok and puddle_ok and len(glass_objs) >= 10,
        "true_glass_panes_count": len(glass_objs),
        "puddle_water_transparent": puddle_ok,
    }

    # 4. Upper Floor Residential Window Height Uniformity Audit
    floor_sills: Dict[float, List[float]] = {}
    floor_heads: Dict[float, List[float]] = {}
    for o in scene.objects:
        if "window_floor_z" in o:
            fz = float(o["window_floor_z"])
            floor_sills.setdefault(fz, []).append(float(o["window_sill_z"]))
            floor_heads.setdefault(fz, []).append(float(o["window_head_z"]))
    align_ok = len(floor_sills) >= 2
    for fz, sills in floor_sills.items():
        if max(sills) - min(sills) > 1e-4:
            align_ok = False
    for fz, heads in floor_heads.items():
        if max(heads) - min(heads) > 1e-4:
            align_ok = False
    checks["window_floor_alignment"] = {
        "pass": align_ok,
        "upper_floors_checked": len(floor_sills),
        "sills_by_floor": {str(k): v for k, v in floor_sills.items()},
    }

    # 5. Crosswalk Multi-Scale Hard-Threshold Shader Check
    cw_mat = bpy.data.materials.get("Mat_CrosswalkPaint")
    gt_nodes = 0
    noise_nodes = 0
    if cw_mat and cw_mat.use_nodes:
        for n in cw_mat.node_tree.nodes:
            if n.type == "MATH" and n.operation == "GREATER_THAN":
                gt_nodes += 1
            if n.type in ("TEX_NOISE", "TEX_VORONOI"):
                noise_nodes += 1
    checks["crosswalk_multiscale_hard_threshold"] = {
        "pass": gt_nodes >= 2 and noise_nodes >= 3,
        "hard_threshold_math_nodes": gt_nodes,
        "multiscale_procedural_nodes": noise_nodes,
    }

    # 6. Convenience Store Interior Completeness Check
    merch_obj = bpy.data.objects.get("Store_Merchandise_Batch")
    merch_count = int(merch_obj["product_item_count"]) if merch_obj and "product_item_count" in merch_obj else 0
    checks["store_interior_completeness"] = {
        "pass": merch_count >= 250 and bpy.data.objects.get("Checkout_MainBody") is not None and bpy.data.objects.get("BeverageCooler_Cabinet") is not None,
        "stocked_merchandise_items": merch_count,
    }

    # 7. Independent Non-Periodic Light Fault Check
    names = list(fault_curves.keys())
    max_autocorr = {}
    for k, cdict in fault_curves.items():
        seq = [cdict[f] for f in sorted(cdict.keys())]
        max_autocorr[k] = round(_autocorrelation_max(seq), 3)
    pair_corr = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            sa = [fault_curves[names[i]][f] for f in sorted(fault_curves[names[i]].keys())]
            sb = [fault_curves[names[j]][f] for f in sorted(fault_curves[names[j]].keys())]
            pair_corr[f"{names[i]}_vs_{names[j]}"] = round(_cross_correlation(sa, sb), 3)

    checks["non_periodic_independent_light_faults"] = {
        "pass": all(v < 0.65 for v in max_autocorr.values()) and all(v < 0.35 for v in pair_corr.values()),
        "max_autocorrelation_lags_3_45": max_autocorr,
        "pairwise_cross_correlation": pair_corr,
    }

    # 8. Frustum Culling Report Summary
    checks["frustum_first_detail_allocation"] = {
        "pass": frustum_report.get("frames_analyzed", 0) == (config.FRAME_END - config.FRAME_START + 1),
        "frames_analyzed": frustum_report.get("frames_analyzed", 0),
        "zones_built": frustum_report.get("zones_built", 0),
        "zones_culled_out_of_view": frustum_report.get("zones_culled_out_of_view", 0),
    }

    overall_pass = all(c["pass"] for c in checks.values())
    report = {"overall_pass": overall_pass, "checks": checks}
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return report


def audit_rendered_image(png_path: str) -> dict:
    """Verify rendered frame has no large dead-black voids and restrained non-blinding highlights."""
    from PIL import Image

    img = Image.open(png_path).convert("RGB")
    arr = np.array(img, dtype=np.uint8)
    total = arr.shape[0] * arr.shape[1]
    max_ch = arr.max(axis=2)
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]

    dead_black_pct = float(np.sum(max_ch <= 2) / total * 100.0)
    near_black_pct = float(np.sum(max_ch <= 8) / total * 100.0)
    clipped_white_pct = float(np.sum(arr.min(axis=2) >= 250) / total * 100.0)
    mean_luma = float(np.mean(luma))
    p5_luma = float(np.percentile(luma, 5))
    p95_luma = float(np.percentile(luma, 95))

    return {
        "image": os.path.basename(png_path),
        "dead_black_pct_le_2": round(dead_black_pct, 3),
        "near_black_pct_le_8": round(near_black_pct, 3),
        "clipped_white_pct_ge_250": round(clipped_white_pct, 3),
        "mean_luma_0_255": round(mean_luma, 2),
        "p5_luma": round(p5_luma, 2),
        "p95_luma": round(p95_luma, 2),
        "pass_no_dead_black": dead_black_pct < 2.0,
        "pass_restrained_highlights": clipped_white_pct < 3.5,
    }
