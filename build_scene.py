"""
Main entry point for building and optionally rendering the physically grounded
Rainy Night Convenience Store Street Block scene in Blender 4.x / 5.x.

Usage:
  blender -b --python build_scene.py -- --render --closeups --samples 64 --res-scale 75
"""

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import bpy
from mathutils import Vector

import config
from src.architecture import build_architecture
from src.audit import audit_rendered_image, run_scene_audit
from src.audio_generator import generate_rainy_night_audio
from src.frustum import _look_at_matrix, setup_locked_camera
from src.lighting_atmosphere import (
    attach_rain_audio_to_sequencer,
    build_lighting_and_atmosphere,
)
from src.materials import build_material_library
from src.signage_posters import build_signage_and_posters
from src.store_interior import build_store_interior
from src.street_block import build_street_block_and_props
from src.street_ground import build_street_ground


def _parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Build Rainy Night Convenience Store Street Block Blender scene.")
    parser.add_argument("--render", action="store_true", help="Render hero & flicker-comparison Cycles previews.")
    parser.add_argument("--closeups", action="store_true", help="Also render street-block overview & diagnostic closeups.")
    parser.add_argument("--samples", type=int, default=64, help="Cycles samples for CLI renders.")
    parser.add_argument("--res-scale", type=int, default=75, help="Resolution percentage (e.g. 50, 75, 100).")
    return parser.parse_args(argv)


def _clear_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def _ensure_textures() -> dict:
    tex_dir = os.path.join(REPO_ROOT, config.TEXTURES_DIR)
    expected = {
        "sign_fascia_main": os.path.join(tex_dir, "sign_fascia_main.png"),
        "sign_blade_vertical": os.path.join(tex_dir, "sign_blade_vertical.png"),
        "interior_menu_board": os.path.join(tex_dir, "interior_menu_board.png"),
        "product_labels_atlas": os.path.join(tex_dir, "product_labels_atlas.png"),
        "poster_01_oden": os.path.join(tex_dir, "poster_01_oden.png"),
        "poster_02_coffee": os.path.join(tex_dir, "poster_02_coffee.png"),
        "poster_03_rent": os.path.join(tex_dir, "poster_03_rent.png"),
        "poster_04_locksmith": os.path.join(tex_dir, "poster_04_locksmith.png"),
        "poster_05_hiring": os.path.join(tex_dir, "poster_05_hiring.png"),
        "poster_06_laundry": os.path.join(tex_dir, "poster_06_laundry.png"),
        "sign_neighbor_hardware": os.path.join(tex_dir, "sign_neighbor_hardware.png"),
        "sign_neighbor_pharmacy": os.path.join(tex_dir, "sign_neighbor_pharmacy.png"),
        "sign_neighbor_barber": os.path.join(tex_dir, "sign_neighbor_barber.png"),
    }
    if all(os.path.exists(p) for p in expected.values()):
        return expected

    from src.texture_generator import generate_all_textures
    return generate_all_textures(tex_dir)


def _render_diagnostic_camera(
    scene: bpy.types.Scene,
    name: str,
    cam_pos: tuple,
    target: tuple,
    lens_mm: float,
    out_path: str,
    samples: int,
    res_pct: int,
) -> None:
    prev_cam = scene.camera
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 140.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = _look_at_matrix(Vector(cam_pos), Vector(target))

    scene.camera = cam_obj
    scene.cycles.samples = samples
    scene.render.resolution_percentage = res_pct
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)

    scene.camera = prev_cam
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data, do_unlink=True)


def main():
    args = _parse_args()
    scene = _clear_scene()

    print("[1/8] Ensuring readable signage, neighbor shop signs, aged posters & product textures...")
    textures = _ensure_textures()

    print("[2/8] Locking first-person camera trajectory and computing per-frame frustums...")
    _, frustum = setup_locked_camera(scene)

    print("[3/8] Building physically calibrated PBR material library (Cycles + EEVEE compatible)...")
    mats = build_material_library(textures, config)

    print("[4/8] Constructing 6-layer street ground (asphalt / +1.5mm crosswalk / +3.0mm puddles / curbs / sidewalk)...")
    build_street_ground(scene, mats, frustum)

    print("[5/8] Constructing load-bearing corner architecture & cohesive urban street block...")
    _, res_light_sockets = build_architecture(scene, mats, frustum)
    _, street_accent_lights = build_street_block_and_props(scene, mats, frustum)

    print("[6/8] Modeling complete convenience store interior & aged non-penetrating signage/posters...")
    _, tube_positions, cooler_positions = build_store_interior(scene, mats, frustum)
    build_signage_and_posters(scene, mats, frustum)

    print("[7/8] Building 5-tier lighting, synced flicker lights, animated falling rain & splashes...")
    _, fault_curves = build_lighting_and_atmosphere(
        scene, mats, frustum, tube_positions, cooler_positions, res_light_sockets, street_accent_lights
    )

    print("[8/8] Synthesizing & embedding stereo rainy-night + sign-buzz audio in VSE...")
    audio_path = os.path.join(REPO_ROOT, "audio", "rainy_night_ambience.wav")
    generate_rainy_night_audio(
        audio_path,
        fault_curves["blade_lightbox"],
        config.BLADE_SIGN_EMISSION_STRENGTH,
        fps=config.FPS,
        num_frames=(config.FRAME_END - config.FRAME_START + 1),
    )
    attach_rain_audio_to_sequencer(scene, audio_path)

    # Export frustum allocation report & run comprehensive audit
    reports_dir = os.path.join(REPO_ROOT, config.REPORTS_DIR)
    frustum_report = frustum.export_report(os.path.join(reports_dir, "frustum_report.json"))
    audit_report = run_scene_audit(
        scene,
        fault_curves,
        frustum_report,
        os.path.join(reports_dir, "audit_report.json"),
    )

    print("\n=== SCENE AUDIT SUMMARY ===")
    for k, v in audit_report["checks"].items():
        status = "PASS" if v["pass"] else "FAIL"
        print(f"  [{status}] {k}")
    print(f"  OVERALL: {'PASS' if audit_report['overall_pass'] else 'FAIL'}\n")

    # Pack all external PNG textures & stereo rain WAV cleanly into the .blend file
    scene.frame_set(config.HERO_FRAME)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    blend_path = os.path.join(REPO_ROOT, config.BLEND_OUTPUT)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved self-contained Blender scene (with packed textures & audio): {blend_path}")

    if args.render:
        renders_dir = os.path.join(REPO_ROOT, config.RENDERS_DIR)
        os.makedirs(renders_dir, exist_ok=True)
        scene.cycles.samples = args.samples
        scene.render.resolution_percentage = args.res_scale

        # 1. Hero First-Person Wide Shot (Frame 24 - blade sign ON)
        hero_path = os.path.join(renders_dir, "hero_fpv_frame024.png")
        scene.frame_set(config.HERO_FRAME)
        scene.render.filepath = hero_path
        print(f"Rendering Hero FPV frame {config.HERO_FRAME} -> {hero_path}")
        bpy.ops.render.render(write_still=True)

        # 2. Find an erratic blade-sign BLACKOUT frame near Hero Frame to visually verify flicker!
        blade_curve = fault_curves["blade_lightbox"]
        dark_candidates = [f for f, v in blade_curve.items() if v < 0.15 and 10 <= f <= 60]
        flicker_frame = dark_candidates[0] if dark_candidates else 40
        flicker_path = os.path.join(renders_dir, f"fpv_flicker_off_frame{flicker_frame:03d}.png")
        scene.frame_set(flicker_frame)
        scene.render.filepath = flicker_path
        print(f"Rendering Flicker-OFF verification frame {flicker_frame} -> {flicker_path}")
        bpy.ops.render.render(write_still=True)

        # Audit hero render histogram
        scene.frame_set(config.HERO_FRAME)
        try:
            img_audit = audit_rendered_image(hero_path)
            audit_report["render_audit_hero"] = img_audit
            with open(os.path.join(reports_dir, "audit_report.json"), "w", encoding="utf-8") as f:
                json.dump(audit_report, f, indent=2, ensure_ascii=False)
            print("Hero Render Histogram Audit:", json.dumps(img_audit, indent=2))
        except Exception as exc:
            print(f"Note: Render histogram audit skipped ({exc})")

        if args.closeups:
            # 3. Cohesive Street-Block Overview (self-check verifying NO isolated store island!)
            _render_diagnostic_camera(
                scene,
                "DiagCam_StreetBlockOverview",
                cam_pos=(-12.5, -15.0, 5.2),
                target=(8.5, 4.5, 3.6),
                lens_mm=24.0,
                out_path=os.path.join(renders_dir, "street_block_overview.png"),
                samples=max(32, args.samples // 2),
                res_pct=args.res_scale,
            )
            # 4. Closer First-Person Approach (Frame 110)
            scene.frame_set(110)
            scene.cycles.samples = max(32, args.samples // 2)
            scene.render.resolution_percentage = args.res_scale
            scene.render.filepath = os.path.join(renders_dir, "fpv_approach_frame110.png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
