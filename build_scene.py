"""
Main entry point for building and optionally rendering the physically grounded
Rainy Night Convenience Store Street Corner scene in Blender 4.x.

Usage:
  blender -b --python build_scene.py -- --render --samples 64 --closeups
"""

import argparse
import json
import os
import sys

# Ensure repo root is importable inside Blender's embedded Python
REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import bpy
from mathutils import Vector

import config
from src.architecture import build_architecture
from src.audit import audit_rendered_image, run_scene_audit
from src.frustum import _look_at_matrix, setup_locked_camera
from src.lighting_atmosphere import build_lighting_and_atmosphere
from src.materials import build_material_library
from src.signage_posters import build_signage_and_posters
from src.store_interior import build_store_interior
from src.street_ground import build_street_ground


def _parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Build Rainy Night Convenience Store Blender scene.")
    parser.add_argument("--render", action="store_true", help="Render hero Cycles preview frame(s).")
    parser.add_argument("--closeups", action="store_true", help="Also render diagnostic close-up verification views.")
    parser.add_argument("--samples", type=int, default=64, help="Cycles samples for CLI renders.")
    parser.add_argument("--res-scale", type=int, default=100, help="Resolution percentage (e.g. 50, 75, 100).")
    return parser.parse_args(argv)


def _clear_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    return scene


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
    cam_data.clip_end = 120.0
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

    print("[1/7] Ensuring readable signage, aged poster, and product textures...")
    textures = _ensure_textures()

    print("[2/7] Locking first-person camera trajectory and computing per-frame frustums...")
    cam_obj, frustum = setup_locked_camera(scene)

    print("[3/7] Building physically calibrated PBR material library...")
    mats = build_material_library(textures, config)

    print("[4/7] Constructing multi-layer street ground (asphalt / +1.5mm crosswalk / +3.0mm puddles / curbs / sidewalk)...")
    build_street_ground(scene, mats, frustum)

    print("[5/7] Constructing load-bearing column-beam-slab architecture & roof...")
    _, res_light_sockets = build_architecture(scene, mats, frustum)

    print("[6/7] Modeling complete convenience store interior & aged non-penetrating signage/posters...")
    _, tube_positions, cooler_positions = build_store_interior(scene, mats, frustum)
    build_signage_and_posters(scene, mats, frustum)

    print("[7/7] Configuring 5-tier lighting, independent aperiodic faults, rain, splashes & mist...")
    _, fault_curves = build_lighting_and_atmosphere(
        scene, mats, frustum, tube_positions, cooler_positions, res_light_sockets
    )

    # Export frustum allocation report & run comprehensive geometry/shader/fault audit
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

    # Set active frame to Hero Frame and save self-contained .blend
    scene.frame_set(config.HERO_FRAME)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    blend_path = os.path.join(REPO_ROOT, config.BLEND_OUTPUT)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved Blender scene: {blend_path}")

    if args.render:
        renders_dir = os.path.join(REPO_ROOT, config.RENDERS_DIR)
        os.makedirs(renders_dir, exist_ok=True)
        scene.cycles.samples = args.samples
        scene.render.resolution_percentage = args.res_scale

        # 1. Hero First-Person Wide Shot (Frame 24)
        hero_path = os.path.join(renders_dir, "hero_fpv_frame024.png")
        scene.frame_set(config.HERO_FRAME)
        scene.render.filepath = hero_path
        print(f"Rendering Hero FPV frame {config.HERO_FRAME} -> {hero_path}")
        bpy.ops.render.render(write_still=True)

        # 2. Closer First-Person Approach Shot (Frame 110)
        approach_path = os.path.join(renders_dir, "fpv_approach_frame110.png")
        scene.frame_set(110)
        scene.render.filepath = approach_path
        print(f"Rendering Approach FPV frame 110 -> {approach_path}")
        bpy.ops.render.render(write_still=True)

        # Audit rendered hero image for dead-black & highlight restraint
        scene.frame_set(config.HERO_FRAME)
        try:
            img_audit = audit_rendered_image(hero_path)
            audit_report["render_audit_hero"] = img_audit
            with open(os.path.join(reports_dir, "audit_report.json"), "w", encoding="utf-8") as f:
                json.dump(audit_report, f, indent=2, ensure_ascii=False)
            print("Hero Render Histogram Audit:", json.dumps(img_audit, indent=2))
        except Exception as exc:
            print(f"Note: Render histogram audit skipped inside Blender Python ({exc})")

        if args.closeups:
            # Diagnostic close-up A: Looking straight into the store through true storefront glass
            _render_diagnostic_camera(
                scene,
                "DiagCam_InteriorGlass",
                cam_pos=(5.2, 0.35, 1.55),
                target=(7.8, 5.4, 1.45),
                lens_mm=32.0,
                out_path=os.path.join(renders_dir, "closeup_interior_glass.png"),
                samples=max(32, args.samples // 2),
                res_pct=args.res_scale,
            )
            # Diagnostic close-up B: Side wall layered curled posters + wet crosswalk/curb
            _render_diagnostic_camera(
                scene,
                "DiagCam_PostersAndGround",
                cam_pos=(-0.3, 6.9, 1.55),
                target=(2.6, 8.9, 1.65),
                lens_mm=35.0,
                out_path=os.path.join(renders_dir, "closeup_posters_wall.png"),
                samples=max(32, args.samples // 2),
                res_pct=args.res_scale,
            )


if __name__ == "__main__":
    main()
