"""
Single source of truth for all physical dimensions, elevations, structural grids,
camera trajectory, lighting budgets, and weather parameters for the Rainy Night
Convenience Store Street Corner scene.

All linear units are in meters (1 Blender Unit = 1.0 m, Z-up).
"""

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Project / Output Paths (relative to repo root)
# ---------------------------------------------------------------------------
TEXTURES_DIR = "textures"
RENDERS_DIR = "renders"
REPORTS_DIR = "build_reports"
BLEND_OUTPUT = "rainy_night_convenience_store.blend"

# ---------------------------------------------------------------------------
# Timeline & Camera Trajectory (Locked FIRST before detail allocation)
# ---------------------------------------------------------------------------
FPS = 24
FRAME_START = 1
FRAME_END = 120
HERO_FRAME = 24  # Wide first-person composition showing road -> store -> roof

CAMERA_LENS_MM = 24.0
CAMERA_SENSOR_WIDTH_MM = 36.0
RENDER_RES_X = 1280
RENDER_RES_Y = 720
CAMERA_EYE_HEIGHT = 1.65  # Realistic adult first-person eye level above road Z=0

# First-person walking approach across the rainy intersection toward the corner store
# Keyframes: (frame, (cam_x, cam_y, cam_z), (target_x, target_y, target_z))
CAMERA_KEYFRAMES = [
    (1,   (-7.80, -10.50, 1.65), (4.60, 3.60, 4.75)),
    (24,  (-7.10, -9.70, 1.66),  (4.70, 3.55, 4.55)),
    (60,  (-5.70, -8.10, 1.64),  (4.95, 3.45, 3.70)),
    (96,  (-4.50, -6.80, 1.66),  (5.30, 3.30, 3.00)),
    (120, (-3.80, -6.00, 1.64),  (5.60, 3.20, 2.65)),
]

# Slight natural human gait head-bob & micro-sway amplitude (meters)
GAIT_BOB_AMPLITUDE_Z = 0.018
GAIT_SWAY_AMPLITUDE_X = 0.012
GAIT_STEP_HZ = 1.65

# ---------------------------------------------------------------------------
# Multi-Layer Street Ground Elevations (1.5mm inter-layer gaps, zero z-fighting)
# ---------------------------------------------------------------------------
Z_ASPHALT_BASE = 0.0000          # Layer 0: Asphalt roadway datum
Z_CROSSWALK_PAINT = 0.0015       # Layer 1: +1.5mm thermoplastic paint film
Z_ROAD_PUDDLE_FILM = 0.0030      # Layer 2: +1.5mm above paint (+3.0mm above asphalt low)
CURB_HEIGHT = 0.1500             # Layer 3: 150mm granite curb height
CURB_WIDTH = 0.1800              # 180mm curb block thickness
CURB_BLOCK_LEN = 1.0000          # 1.0m standard granite curb modules
CURB_CORNER_RADIUS = 1.2000      # Rounded street corner curb radius
Z_SIDEWALK_BASE = 0.1500         # Layer 4: Sidewalk paving datum flush with curb top
Z_SIDEWALK_PUDDLE = 0.1515       # Layer 5: +1.5mm thin sidewalk puddle sheet
Z_TACTILE_RELIEF = 0.0040        # +4mm tactile paving studs/bars

# Roadway extents (large enough to meet distant misty city blocks cleanly)
ROAD_X_MIN = -36.0
ROAD_X_MAX = 46.0
ROAD_Y_MIN = -30.0
ROAD_Y_MAX = 46.0

# ---------------------------------------------------------------------------
# Corner Mixed-Use Building Structural Grid (Real-World Column-Beam-Slab)
# ---------------------------------------------------------------------------
# Building corner sits behind front sidewalk (2.80m deep) & side sidewalk (2.60m deep)
BLDG_X0 = 2.60
BLDG_Y0 = 2.80

# 3 structural bays along Front (X) x 2 structural bays along Side (Y)
BAY_WIDTHS_X = [3.80, 3.80, 3.80]  # Total width = 11.40 m (X: 2.60 -> 14.00)
BAY_DEPTHS_Y = [4.20, 4.20]        # Total depth = 8.40 m  (Y: 2.80 -> 11.20)
BLDG_X1 = BLDG_X0 + sum(BAY_WIDTHS_X)
BLDG_Y1 = BLDG_Y0 + sum(BAY_DEPTHS_Y)

# Structural member dimensions
COL_SIZE = 0.44                    # 440mm x 440mm RC columns
BEAM_DEPTH = 0.42                  # 420mm deep perimeter spandrel beams
SLAB_THICKNESS = 0.18              # 180mm reinforced concrete floor slabs
EXT_WALL_THICKNESS = 0.24          # 240mm masonry/concrete infill exterior walls
PLINTH_HEIGHT = 0.52               # 520mm granite base skirting (勒脚)
PLINTH_PROJECTION = 0.025          # 25mm proud of wall face

# Vertical floor schedule (measured from Z_SIDEWALK_BASE = 0.15m)
FLOOR_1_HEIGHT = 3.80              # Ground floor commercial (Convenience Store)
FLOOR_2_HEIGHT = 2.90              # 2F residential
FLOOR_3_HEIGHT = 2.90              # 3F residential
PARAPET_HEIGHT = 1.05              # Roof parapet (女儿墙) above roof slab
PARAPET_THICKNESS = 0.24
COPING_OVERHANG = 0.045            # Parapet coping cap (压顶) overhang
COPING_HEIGHT = 0.09

Z_F1_FLOOR = Z_SIDEWALK_BASE       # 0.15m (store floor stepped +0.04m inside entrance)
Z_STORE_INTERIOR_FLOOR = Z_F1_FLOOR + 0.04  # 0.19m (prevents street rainwater intrusion)
Z_F2_FLOOR = Z_F1_FLOOR + FLOOR_1_HEIGHT    # 3.95m
Z_F3_FLOOR = Z_F2_FLOOR + FLOOR_2_HEIGHT    # 6.85m
Z_ROOF_SLAB = Z_F3_FLOOR + FLOOR_3_HEIGHT   # 9.75m
Z_PARAPET_TOP = Z_ROOF_SLAB + PARAPET_HEIGHT  # 10.80m

# Residential window schedule (STRICTLY uniform per floor & vertically aligned!)
RES_WIN_SILL_REL = 0.90            # Sill height above floor slab
RES_WIN_HEIGHT = 1.48              # Opening height (head at +2.38m)
RES_WIN_WIDTH = 1.46               # Opening width centered in each structural bay
RES_WIN_SILL_THICK = 0.08          # Real concrete sill thickness
RES_WIN_SILL_PROJ = 0.075          # Outward sill projection
RES_WIN_CASING_WIDTH = 0.10        # Perimeter window casing (窗套) width
RES_WIN_CASING_PROJ = 0.030        # Casing relief proud of wall

# Commercial storefront schedule (Ground Floor)
STORE_GLASS_TOP_REL = 2.95         # Glass top relative to F1 floor
STORE_GLASS_THICKNESS = 0.012      # 12mm real tempered architectural glass
RES_GLASS_THICKNESS = 0.008        # 8mm double-pane residential glass
CANOPY_Z = Z_F1_FLOOR + 3.15       # Cantilevered fascia/canopy elevation
CANOPY_DEPTH = 0.72                # Outward projection over sidewalk
CANOPY_HEIGHT = 0.68               # Fascia lightbox height

# ---------------------------------------------------------------------------
# Signage & Poster Physical Clearance Constraints
# ---------------------------------------------------------------------------
POSTER_MIN_WALL_OFFSET = 0.004     # Minimum +4mm outside wall face (strictly > 0)
POSTER_LAYER_STEP = 0.003          # +3mm between overlapping posters (zero z-fighting)

# ---------------------------------------------------------------------------
# Rain, Wind & Atmosphere Parameters
# ---------------------------------------------------------------------------
WIND_VELOCITY = (-2.6, 1.1, 0.0)   # m/s lateral wind
RAIN_FALL_SPEED = -7.8             # m/s terminal velocity
# Rain streak direction vector (normalized)
_rlen = math.sqrt(WIND_VELOCITY[0]**2 + WIND_VELOCITY[1]**2 + RAIN_FALL_SPEED**2)
RAIN_DIR = (
    WIND_VELOCITY[0] / _rlen,
    WIND_VELOCITY[1] / _rlen,
    RAIN_FALL_SPEED / _rlen,
)

# ---------------------------------------------------------------------------
# Lighting Hierarchy Budgets (Restrained, Physically Calibrated, Vivid Night Mood)
# ---------------------------------------------------------------------------
SKY_AMBIENT_STRENGTH = 0.88        # Rich cool-slate overcast cloud fill (reveals entire block, zero dead black)
STREETLAMP_POWER_W = 520.0         # Warm 2900K sodium/streetlamp key lighting across wet road & crosswalk
STREETLAMP_POS = (-0.55, -0.55, 6.20)
STORE_TUBE_POWER_W = 52.0          # Crisp, inviting convenience store interior fluorescent lights (4700K)
COOLER_STRIP_POWER_W = 20.0        # Interior refrigerated cooler strip light (5800K)
SIGN_EMISSION_STRENGTH = 2.05      # Crisp readable localized fascia lightbox
BLADE_SIGN_EMISSION_STRENGTH = 2.25 # Side projecting vertical sign (vivid flickering accent)
BLADE_SIGN_LIGHT_W = 55.0          # Physical flicker bounce light illuminating wet wall, rain & puddles!
RES_WINDOW_DIM_POWER_W = 10.5      # Faint warm recessed residential room light (2700K)
DISTANT_WINDOW_DIM_POWER_W = 3.2   # Barely perceptible forgotten-light hint across street
MIST_DENSITY = 0.0042              # Subtle atmospheric mist for natural distance rolloff & streetlamp cones
MIST_ANISOTROPY = 0.58             # Realistic forward scatter around streetlamps & traffic signal

# Random seeds for independent non-periodic light faults
FAULT_SEED_FASCIA = 104729
FAULT_SEED_BLADE = 224737
FAULT_SEED_INTERIOR_TUBE = 350377
