"""
Camera trajectory locking and per-frame frustum culling analyzer.

Locks the first-person camera path FIRST, evaluates the exact 6 world-space
frustum planes for every frame in [FRAME_START, FRAME_END], and provides fast
AABB-vs-frustum queries (including optional planar wet-road reflection checks)
so geometry and detail are only invested inside what the camera actually sees.
"""

import json
import math
import os
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Matrix, Vector

import config


def _lerp_vec(a: Vector, b: Vector, t: float) -> Vector:
    return a.lerp(b, t)


def _sample_camera_pose(frame: int) -> Tuple[Vector, Vector]:
    """Interpolate smooth first-person walking camera position and look-at target."""
    kfs = config.CAMERA_KEYFRAMES
    if frame <= kfs[0][0]:
        pos = Vector(kfs[0][1])
        tgt = Vector(kfs[0][2])
    elif frame >= kfs[-1][0]:
        pos = Vector(kfs[-1][1])
        tgt = Vector(kfs[-1][2])
    else:
        pos = Vector(kfs[0][1])
        tgt = Vector(kfs[0][2])
        for i in range(len(kfs) - 1):
            f0, p0, t0 = kfs[i]
            f1, p1, t1 = kfs[i + 1]
            if f0 <= frame <= f1:
                u = (frame - f0) / max(1, (f1 - f0))
                # Smoothstep easing for natural human walking acceleration
                s = u * u * (3.0 - 2.0 * u)
                pos = _lerp_vec(Vector(p0), Vector(p1), s)
                tgt = _lerp_vec(Vector(t0), Vector(t1), s)
                break

    # Subtle natural walking gait head-bob & horizontal sway
    t_sec = (frame - config.FRAME_START) / float(config.FPS)
    phase = 2.0 * math.pi * config.GAIT_STEP_HZ * t_sec
    pos.z += math.sin(phase) * config.GAIT_BOB_AMPLITUDE_Z
    pos.x += math.cos(phase * 0.5) * config.GAIT_SWAY_AMPLITUDE_X
    return pos, tgt


def _look_at_matrix(cam_pos: Vector, target: Vector) -> Matrix:
    """Return Blender camera world matrix (-Z forward, +Y up) pointing at target."""
    direction = (target - cam_pos).normalized()
    rot_quat = direction.to_track_quat("-Z", "Y")
    mat = rot_quat.to_matrix().to_4x4()
    mat.translation = cam_pos
    return mat


def _plane_from_points(p0: Vector, p1: Vector, p2: Vector) -> Tuple[Vector, float]:
    """Return (unit_normal, d) such that normal.dot(x) + d >= 0 on positive side."""
    n = (p1 - p0).cross(p2 - p0).normalized()
    d = -n.dot(p0)
    return n, d


class FrustumAnalyzer:
    """Evaluates per-frame camera frustums and gates detail construction."""

    def __init__(self, scene: bpy.types.Scene, cam_obj: bpy.types.Object):
        self.scene = scene
        self.cam_obj = cam_obj
        # frame -> list of 6 (normal, d) planes pointing INWARD into frustum
        self.frame_planes: Dict[int, List[Tuple[Vector, float]]] = {}
        self.frame_corners: Dict[int, Tuple[Vector, List[Vector]]] = {}
        self.visibility_log: List[dict] = []
        self._evaluate_all_frames()

    def _evaluate_all_frames(self) -> None:
        cam_data = self.cam_obj.data
        clip_start = cam_data.clip_start
        clip_end = cam_data.clip_end

        saved_frame = self.scene.frame_current
        for frame in range(config.FRAME_START, config.FRAME_END + 1):
            self.scene.frame_set(frame)
            mw = self.cam_obj.matrix_world.copy()
            origin = mw.translation.copy()

            # Local corners at z = -1 (or near view plane): [TR, BR, BL, TL]
            local_frame = [Vector(c) for c in cam_data.view_frame(scene=self.scene)]
            # Scale local rays to clip_start and clip_end along camera -Z
            near_pts = []
            far_pts = []
            for c in local_frame:
                scale_near = clip_start / abs(c.z)
                scale_far = clip_end / abs(c.z)
                near_pts.append(mw @ (c * scale_near))
                far_pts.append(mw @ (c * scale_far))

            tr_n, br_n, bl_n, tl_n = near_pts
            tr_f, br_f, bl_f, tl_f = far_pts
            center = (tr_n + br_n + bl_n + tl_n + tr_f + br_f + bl_f + tl_f) / 8.0

            raw_planes = [
                _plane_from_points(origin, tl_f, tr_f),  # Top
                _plane_from_points(origin, br_f, bl_f),  # Bottom
                _plane_from_points(origin, bl_f, tl_f),  # Left
                _plane_from_points(origin, tr_f, br_f),  # Right
                _plane_from_points(tl_n, tr_n, br_n),    # Near
                _plane_from_points(tr_f, tl_f, bl_f),    # Far
            ]
            # Orient every plane normal strictly INWARD toward frustum center
            inward_planes = []
            for n, d in raw_planes:
                if n.dot(center) + d < 0.0:
                    n = -n
                    d = -d
                inward_planes.append((n, d))

            self.frame_planes[frame] = inward_planes
            if frame in (config.FRAME_START, config.HERO_FRAME, config.FRAME_END):
                self.frame_corners[frame] = (origin, far_pts)

        self.scene.frame_set(saved_frame)

    @staticmethod
    def _aabb_intersects_planes(
        min_pt: Vector, max_pt: Vector, planes: List[Tuple[Vector, float]], margin: float
    ) -> bool:
        bmin = Vector((min_pt.x - margin, min_pt.y - margin, min_pt.z - margin))
        bmax = Vector((max_pt.x + margin, max_pt.y + margin, max_pt.z + margin))
        for n, d in planes:
            # Positive vertex (furthest along inward normal)
            px = bmax.x if n.x >= 0.0 else bmin.x
            py = bmax.y if n.y >= 0.0 else bmin.y
            pz = bmax.z if n.z >= 0.0 else bmin.z
            if n.x * px + n.y * py + n.z * pz + d < 0.0:
                return False
        return True

    def query_box(
        self,
        zone_name: str,
        min_xyz: Tuple[float, float, float],
        max_xyz: Tuple[float, float, float],
        margin: float = 0.25,
        include_wet_reflection: bool = True,
        outward_normal: Optional[Tuple[float, float, float]] = None,
    ) -> bool:
        """
        Check if an axis-aligned box enters the camera frustum on ANY frame
        (or its planar mirror across Z=0 wet road if include_wet_reflection=True).
        When outward_normal is supplied, also verifies the face is front-facing
        toward at least one camera pose across the locked trajectory.
        Logs the decision for the frustum allocation audit report.
        """
        bmin = Vector(min_xyz)
        bmax = Vector(max_xyz)
        center = 0.5 * (bmin + bmax)
        # Mirror across Z=0 (wet asphalt/puddle reflection)
        rmin = Vector((bmin.x, bmin.y, -bmax.z))
        rmax = Vector((bmax.x, bmax.y, -bmin.z))
        norm_vec = Vector(outward_normal).normalized() if outward_normal is not None else None

        direct_frames = []
        refl_frames = []

        for frame, planes in self.frame_planes.items():
            if norm_vec is not None:
                cam_pos, _ = _sample_camera_pose(frame)
                if (cam_pos - center).dot(norm_vec) <= 0.0:
                    continue
            if self._aabb_intersects_planes(bmin, bmax, planes, margin):
                direct_frames.append(frame)
            elif include_wet_reflection and self._aabb_intersects_planes(rmin, rmax, planes, margin):
                refl_frames.append(frame)

        visible = bool(direct_frames or refl_frames)
        status = (
            "HERO_IN_FRUSTUM"
            if direct_frames
            else ("REFLECTION_ONLY" if refl_frames else "CULLED_OUT_OF_VIEW")
        )
        self.visibility_log.append(
            {
                "zone": zone_name,
                "bounds_min": [round(v, 3) for v in min_xyz],
                "bounds_max": [round(v, 3) for v in max_xyz],
                "status": status,
                "direct_visible_frames": len(direct_frames),
                "reflection_only_frames": len(refl_frames),
                "first_frame": direct_frames[0] if direct_frames else (refl_frames[0] if refl_frames else None),
                "last_frame": direct_frames[-1] if direct_frames else (refl_frames[-1] if refl_frames else None),
                "detail_allocated": visible,
            }
        )
        return visible

    def export_report(self, output_path: str) -> dict:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        built = sum(1 for item in self.visibility_log if item["detail_allocated"])
        culled = sum(1 for item in self.visibility_log if not item["detail_allocated"])
        report = {
            "frames_analyzed": len(self.frame_planes),
            "frame_range": [config.FRAME_START, config.FRAME_END],
            "camera_lens_mm": config.CAMERA_LENS_MM,
            "resolution": [config.RENDER_RES_X, config.RENDER_RES_Y],
            "zones_evaluated": len(self.visibility_log),
            "zones_built": built,
            "zones_culled_out_of_view": culled,
            "zones": self.visibility_log,
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        return report


def setup_locked_camera(scene: bpy.types.Scene) -> Tuple[bpy.types.Object, FrustumAnalyzer]:
    """Create and keyframe the locked first-person camera and compute per-frame frustums."""
    scene.render.fps = config.FPS
    scene.frame_start = config.FRAME_START
    scene.frame_end = config.FRAME_END
    scene.render.resolution_x = config.RENDER_RES_X
    scene.render.resolution_y = config.RENDER_RES_Y
    scene.render.resolution_percentage = 100

    cam_data = bpy.data.cameras.new("FirstPersonCamera")
    cam_data.lens = config.CAMERA_LENS_MM
    cam_data.sensor_width = config.CAMERA_SENSOR_WIDTH_MM
    cam_data.clip_start = 0.15
    cam_data.clip_end = 120.0
    # Subtle realistic DoF focused on storefront corner (~12m)
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 12.5
    cam_data.dof.aperture_fstop = 4.0

    cam_obj = bpy.data.objects.new("FirstPersonCamera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Bake per-frame locked trajectory (including realistic gait motion)
    for frame in range(config.FRAME_START, config.FRAME_END + 1):
        pos, tgt = _sample_camera_pose(frame)
        mat = _look_at_matrix(pos, tgt)
        loc, rot, _ = mat.decompose()
        cam_obj.location = loc
        cam_obj.rotation_mode = "QUATERNION"
        cam_obj.rotation_quaternion = rot
        cam_obj.keyframe_insert(data_path="location", frame=frame)
        cam_obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)

    scene.frame_set(config.HERO_FRAME)
    analyzer = FrustumAnalyzer(scene, cam_obj)
    return cam_obj, analyzer
