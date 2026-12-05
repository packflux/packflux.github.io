"""PackForge v0.5.0 — 3D Model & Keyframe Animation Compiler (Animated Java-inspired, 1.21.11).

Pure Python 3 stdlib:
- Hierarchical bone skeletons (parent -> child forward kinematics via unit quaternions).
- Per-bone Minecraft 1.21.11 Resourcepack `items/` + `models/item/` JSON (pivot-centered at [8,8,8]).
- Built-in pure-Python 64x64 4-quadrant armored/glowing PNG atlas generator (plus custom PNG support).
- Multi-instance Datapack animation playback under `_mcide/models/<id>/` using `execute on passengers`
  + `item_display` `transformation` + `start_interpolation:0` for smooth 60 FPS GPU interpolation.
- Seamless binding into Custom Entities (`core/entities.py`) or standalone summoning.
"""

from __future__ import annotations

import json
import math
import re
import struct
import zlib
from typing import Any, Dict, List, Optional, Tuple

from .constants import GENERATED_HEADER, INTERNAL_DIR, META_DIR
from .vfs import BaseFS

ID_RE = re.compile(r"[^a-z0-9_]+")

UV_REGIONS: Dict[str, Tuple[int, int, int, int]] = {
    "armor": (0, 0, 8, 8),
    "trim": (8, 0, 16, 8),
    "core": (0, 8, 8, 16),
    "face": (8, 8, 16, 16),
}

EASINGS = ["linear", "ease", "step"]

MOUNT_PRESETS = [
    {"id": "ground", "label": "Standalone Ground (0.0)", "y_offset": 0.0},
    {"id": "humanoid", "label": "Humanoid Mob Mount (-1.95)", "y_offset": -1.95},
    {"id": "golem", "label": "Iron Golem Mount (-2.7)", "y_offset": -2.7},
    {"id": "small", "label": "Small Mob Mount (-0.9)", "y_offset": -0.9},
]


def sanitize_id(raw: str, fallback: str = "model") -> str:
    s = ID_RE.sub("_", (raw or "").strip().lower()).strip("_")
    return s or fallback


def _fmt_f(v: float) -> str:
    if abs(v) < 1e-5:
        v = 0.0
    s = f"{float(v):.5f}".rstrip("0").rstrip(".")
    if "." not in s:
        s += ".0"
    return f"{s}f"


def _vec3(raw: Any, default: Tuple[float, float, float] = (0.0, 0.0, 0.0)) -> List[float]:
    if isinstance(raw, (list, tuple)) and len(raw) == 3:
        try:
            return [round(float(raw[0]), 4), round(float(raw[1]), 4), round(float(raw[2]), 4)]
        except Exception:
            pass
    return [default[0], default[1], default[2]]


# =====================================================================
# Pure-Python 3D Quaternion & Forward Kinematics Math
# Right-handed Rig Space: +X = Left, +Y = Up, +Z = Forward (16 px = 1 block)
# =====================================================================

def _euler_deg_to_quat(rx_deg: float, ry_deg: float, rz_deg: float) -> Tuple[float, float, float, float]:
    """Convert XYZ intrinsic / ZYX extrinsic Euler angles (degrees) to unit quaternion (x, y, z, w).

    Order matches q = qz * qy * qx (applied to vector as Rz(Ry(Rx(v)))).
    """
    hx = math.radians(rx_deg) * 0.5
    hy = math.radians(ry_deg) * 0.5
    hz = math.radians(rz_deg) * 0.5
    cx, sx = math.cos(hx), math.sin(hx)
    cy, sy = math.cos(hy), math.sin(hy)
    cz, sz = math.cos(hz), math.sin(hz)
    # q = qz * qy * qx
    qx = sx * cy * cz - cx * sy * sz
    qy = cx * sy * cz + sx * cy * sz
    qz = cx * cy * sz - sx * sy * cz
    qw = cx * cy * cz + sx * sy * sz
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    return (qx / n, qy / n, qz / n, qw / n)


def _quat_mul(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
) -> Tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    x = aw * bx + ax * bw + ay * bz - az * by
    y = aw * by - ax * bz + ay * bw + az * bx
    z = aw * bz + ax * by - ay * bx + az * bw
    w = aw * bw - ax * bx - ay * by - az * bz
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    return (x / n, y / n, z / n, w / n)


def _quat_rot_vec(
    q: Tuple[float, float, float, float],
    v: Tuple[float, float, float],
) -> Tuple[float, float, float]:
    qx, qy, qz, qw = q
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v)
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    # v' = v + qw * t + cross(q.xyz, t)
    rx = vx + qw * tx + (qy * tz - qz * ty)
    ry = vy + qw * ty + (qz * tx - qx * tz)
    rz = vz + qw * tz + (qx * ty - qy * tx)
    return (rx, ry, rz)


def _interp_channel(keyframes: List[dict], tick: float) -> Tuple[List[float], List[float], List[float]]:
    """Interpolate a bone's local (pos_px, rot_deg, scale) at `tick`."""
    if not keyframes:
        return ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0])
    kfs = sorted(keyframes, key=lambda k: float(k.get("tick", 0)))
    if tick <= kfs[0]["tick"]:
        k = kfs[0]
        return (list(k["pos"]), list(k["rot"]), list(k["scale"]))
    if tick >= kfs[-1]["tick"]:
        k = kfs[-1]
        return (list(k["pos"]), list(k["rot"]), list(k["scale"]))

    prev_k = kfs[0]
    next_k = kfs[-1]
    for i in range(len(kfs) - 1):
        if kfs[i]["tick"] <= tick <= kfs[i + 1]["tick"]:
            prev_k = kfs[i]
            next_k = kfs[i + 1]
            break

    span = float(next_k["tick"]) - float(prev_k["tick"])
    if span <= 1e-6:
        return (list(next_k["pos"]), list(next_k["rot"]), list(next_k["scale"]))

    t = (tick - float(prev_k["tick"])) / span
    easing = prev_k.get("easing", "linear")
    if easing == "step":
        t = 0.0 if t < 1.0 else 1.0
    elif easing == "ease":
        # Smoothstep cosine ease-in-out
        t = 0.5 - 0.5 * math.cos(math.pi * t)

    pos = [prev_k["pos"][i] + (next_k["pos"][i] - prev_k["pos"][i]) * t for i in range(3)]
    rot = [prev_k["rot"][i] + (next_k["rot"][i] - prev_k["rot"][i]) * t for i in range(3)]
    scl = [prev_k["scale"][i] + (next_k["scale"][i] - prev_k["scale"][i]) * t for i in range(3)]
    return (pos, rot, scl)


def evaluate_rig_pose(
    model: dict,
    anim: Optional[dict] = None,
    tick: float = 0.0,
) -> Dict[str, dict]:
    """Compute world-space Minecraft `item_display` transform for every bone at `tick`.

    Returns `{bone_id: {"translation": [tx,ty,tz], "left_rotation": [qx,qy,qz,qw], "scale": [sx,sy,sz]}}`
    in block units (ready for Minecraft 1.21.11 `transformation` NBT!).
    """
    bones = model.get("bones") or []
    by_id = {b["id"]: b for b in bones}
    rig_scale = float(model.get("scale", 1.0))
    y_offset = float(model.get("mount_y_offset", 0.0))
    kf_map = (anim or {}).get("keyframes") or {}

    memo: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float, float], Tuple[float, float, float]]] = {}

    def solve(bid: str, visiting: set) -> Tuple[Tuple[float, float, float], Tuple[float, float, float, float], Tuple[float, float, float]]:
        if bid in memo:
            return memo[bid]
        b = by_id[bid]
        parent_id = b.get("parent") or ""
        piv = b["pivot"]
        rest_rot = b["rotation"]
        kfs = kf_map.get(bid) or []
        d_pos, d_rot, d_scl = _interp_channel(kfs, tick) if anim is not None else ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0])

        local_q = _euler_deg_to_quat(
            rest_rot[0] + d_rot[0],
            rest_rot[1] + d_rot[1],
            rest_rot[2] + d_rot[2],
        )

        if parent_id and parent_id in by_id and parent_id not in visiting:
            visiting.add(bid)
            p_pos, p_q, p_scl = solve(parent_id, visiting)
            p_piv = by_id[parent_id]["pivot"]
            rel = (
                (piv[0] - p_piv[0] + d_pos[0]) * p_scl[0],
                (piv[1] - p_piv[1] + d_pos[1]) * p_scl[1],
                (piv[2] - p_piv[2] + d_pos[2]) * p_scl[2],
            )
            rot_rel = _quat_rot_vec(p_q, rel)
            w_pos = (p_pos[0] + rot_rel[0], p_pos[1] + rot_rel[1], p_pos[2] + rot_rel[2])
            w_q = _quat_mul(p_q, local_q)
            w_scl = (p_scl[0] * d_scl[0], p_scl[1] * d_scl[1], p_scl[2] * d_scl[2])
        else:
            w_pos = (piv[0] + d_pos[0], piv[1] + d_pos[1], piv[2] + d_pos[2])
            w_q = local_q
            w_scl = (d_scl[0], d_scl[1], d_scl[2])

        memo[bid] = (w_pos, w_q, w_scl)
        return memo[bid]

    result: Dict[str, dict] = {}
    for b in bones:
        w_pos, w_q, w_scl = solve(b["id"], set())
        # Convert rig pixels (16 px = 1 block) to world blocks and apply global rig_scale + mount_y_offset
        tx = (w_pos[0] / 16.0) * rig_scale
        ty = (w_pos[1] / 16.0) * rig_scale + y_offset
        tz = (w_pos[2] / 16.0) * rig_scale
        sx = w_scl[0] * rig_scale
        sy = w_scl[1] * rig_scale
        sz = w_scl[2] * rig_scale
        result[b["id"]] = {
            "translation": [round(tx, 5), round(ty, 5), round(tz, 5)],
            "left_rotation": [round(w_q[0], 5), round(w_q[1], 5), round(w_q[2], 5), round(w_q[3], 5)],
            "scale": [round(sx, 5), round(sy, 5), round(sz, 5)],
        }
    return result


# =====================================================================
# Pure-Python 64x64 4-Quadrant Texture Atlas Generator
# =====================================================================

def _hex_to_rgb(h: str, fallback: Tuple[int, int, int]) -> Tuple[int, int, int]:
    h = (h or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except Exception:
            pass
    return fallback


def make_rig_atlas_png(
    primary_hex: str = "#222c44",
    trim_hex: str = "#d9a526",
    glow_hex: str = "#0ea5e9",
) -> bytes:
    """Generate a clean 64x64 4-quadrant RGBA texture atlas (armor / trim / core / visor)."""
    pr = _hex_to_rgb(primary_hex, (34, 44, 68))
    tr = _hex_to_rgb(trim_hex, (217, 165, 38))
    gl = _hex_to_rgb(glow_hex, (14, 165, 233))
    dk = (max(0, pr[0] // 2), max(0, pr[1] // 2), max(0, pr[2] // 2), 255)
    gl_hi = (min(255, gl[0] + 110), min(255, gl[1] + 110), min(255, gl[2] + 110), 255)
    pr_a = (pr[0], pr[1], pr[2], 255)
    tr_a = (tr[0], tr[1], tr[2], 255)
    gl_a = (gl[0], gl[1], gl[2], 255)

    W = H = 64
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            if x < 32 and y < 32:
                border = (x < 3 or x >= 29 or y < 3 or y >= 29)
                rivet = (x in (5, 6, 25, 26) and y in (5, 6, 25, 26))
                seam = (x == 16 or y == 16)
                if rivet:
                    c = tr_a
                elif border or seam:
                    c = dk
                else:
                    n = ((x * 7 + y * 13) % 3) * 4 - 4
                    c = (max(0, min(255, pr[0] + n)), max(0, min(255, pr[1] + n)), max(0, min(255, pr[2] + n)), 255)
            elif x >= 32 and y < 32:
                lx, ly = x - 32, y
                if lx < 3 or lx >= 29 or ly < 3 or ly >= 29:
                    c = dk
                elif ly % 6 in (0, 1):
                    c = tr_a
                else:
                    c = pr_a
            elif x < 32 and y >= 32:
                lx, ly = x, y - 32
                dist = abs(lx - 15.5) + abs(ly - 15.5)
                if dist < 8:
                    c = gl_hi
                elif dist < 15:
                    c = gl_a
                elif lx < 2 or lx >= 30 or ly < 2 or ly >= 30:
                    c = tr_a
                else:
                    c = dk
            else:
                lx, ly = x - 32, y - 32
                if 11 <= ly <= 17 and 5 <= lx <= 26:
                    if 13 <= ly <= 15 and (7 <= lx <= 13 or 18 <= lx <= 24):
                        c = gl_hi
                    elif 12 <= ly <= 16 and 6 <= lx <= 25:
                        c = gl_a
                    else:
                        c = dk
                elif lx < 3 or lx >= 29 or ly < 3 or ly >= 29:
                    c = tr_a
                else:
                    c = pr_a
            raw.extend(c)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


# =====================================================================
# Starter Presets (ready-to-animate 3D skeletons!)
# =====================================================================

def get_rig_presets() -> Dict[str, dict]:
    """Built-in starter 3D rigs with hierarchical bones & smooth keyframe clips."""
    return {
        "golem_rig": {
            "id": "arcane_golem_rig",
            "name": "Arcane Golem Rig",
            "scale": 1.15,
            "mount_y_offset": 0.0,
            "bright": False,
            "palette": {"primary": "#222c44", "trim": "#d9a526", "glow": "#0ea5e9"},
            "bones": [
                {
                    "id": "root",
                    "parent": "",
                    "pivot": [0, 10, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "waist", "from": [-4.5, 9.5, -3], "to": [4.5, 13, 3], "uv": "trim"},
                    ],
                },
                {
                    "id": "torso",
                    "parent": "root",
                    "pivot": [0, 13, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "chest", "from": [-6.5, 13, -4], "to": [6.5, 24, 4], "uv": "armor"},
                        {"name": "core", "from": [-2.5, 15.5, -4.6], "to": [2.5, 20.5, 4.6], "uv": "core"},
                    ],
                },
                {
                    "id": "head",
                    "parent": "torso",
                    "pivot": [0, 24, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "skull", "from": [-4, 24, -3.5], "to": [4, 31.5, 3.5], "uv": "armor", "front_uv": "face"},
                        {"name": "crown", "from": [-2, 32, -2], "to": [2, 35, 2], "uv": "core"},
                    ],
                },
                {
                    "id": "arm_l",
                    "parent": "torso",
                    "pivot": [8.5, 22, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "pauldron_l", "from": [6.2, 20, -4], "to": [11.5, 25.5, 4], "uv": "trim"},
                        {"name": "forearm_l", "from": [6.5, 8.5, -3], "to": [11, 20, 3], "uv": "armor"},
                        {"name": "fist_l", "from": [6.3, 6, -3.2], "to": [11.2, 8.8, 3.2], "uv": "core"},
                    ],
                },
                {
                    "id": "arm_r",
                    "parent": "torso",
                    "pivot": [-8.5, 22, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "pauldron_r", "from": [-11.5, 20, -4], "to": [-6.2, 25.5, 4], "uv": "trim"},
                        {"name": "forearm_r", "from": [-11, 8.5, -3], "to": [-6.5, 20, 3], "uv": "armor"},
                        {"name": "fist_r", "from": [-11.2, 6, -3.2], "to": [-6.3, 8.8, 3.2], "uv": "core"},
                    ],
                },
                {
                    "id": "leg_l",
                    "parent": "root",
                    "pivot": [3, 10, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "thigh_l", "from": [1, 0, -2.5], "to": [5, 10, 2.5], "uv": "armor"},
                    ],
                },
                {
                    "id": "leg_r",
                    "parent": "root",
                    "pivot": [-3, 10, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "thigh_r", "from": [-5, 0, -2.5], "to": [-1, 10, 2.5], "uv": "armor"},
                    ],
                },
            ],
            "animations": [
                {
                    "id": "idle",
                    "name": "Idle Breathing",
                    "length_ticks": 40,
                    "loop": True,
                    "step_ticks": 5,
                    "keyframes": {
                        "torso": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 1.0, 0], "rot": [3, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 40, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "head": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, -8, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0.5, 0], "rot": [-4, 8, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 40, "pos": [0, 0, 0], "rot": [0, -8, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_l": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, -4], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [-8, 0, -8], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 40, "pos": [0, 0, 0], "rot": [0, 0, -4], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_r": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 4], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [-8, 0, 8], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 40, "pos": [0, 0, 0], "rot": [0, 0, 4], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
                {
                    "id": "walk",
                    "name": "Heavy Walk Cycle",
                    "length_ticks": 20,
                    "loop": True,
                    "step_ticks": 5,
                    "keyframes": {
                        "root": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 5, "pos": [0, 1.2, 0], "rot": [0, 4, 2], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 15, "pos": [0, 1.2, 0], "rot": [0, -4, -2], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_l": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [-35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 0, 0], "rot": [35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [-35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_r": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 0, 0], "rot": [-35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [35, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "leg_l": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 0, 0], "rot": [-30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "leg_r": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [-30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 0, 0], "rot": [30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [-30, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
                {
                    "id": "attack",
                    "name": "Overhead Smash",
                    "length_ticks": 20,
                    "loop": False,
                    "step_ticks": 4,
                    "keyframes": {
                        "torso": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 8, "pos": [0, 1.5, -1], "rot": [-18, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 12, "pos": [0, -1.5, 2], "rot": [28, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_l": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 8, "pos": [0, 0, 0], "rot": [-155, 0, -10], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 12, "pos": [0, 0, 0], "rot": [-45, 0, 5], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "arm_r": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 8, "pos": [0, 0, 0], "rot": [-155, 0, 10], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 12, "pos": [0, 0, 0], "rot": [-45, 0, -5], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
            ],
        },
        "turret_rig": {
            "id": "arcane_turret_rig",
            "name": "Arcane Turret Rig",
            "scale": 1.2,
            "mount_y_offset": 0.0,
            "bright": True,
            "palette": {"primary": "#302844", "trim": "#eab308", "glow": "#a855f7"},
            "bones": [
                {
                    "id": "base",
                    "parent": "",
                    "pivot": [0, 0, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "pedestal", "from": [-7, 0, -7], "to": [7, 3, 7], "uv": "armor"},
                        {"name": "collar", "from": [-5, 3, -5], "to": [5, 6, 5], "uv": "trim"},
                        {"name": "pillar", "from": [-2.5, 6, -2.5], "to": [2.5, 14, 2.5], "uv": "core"},
                    ],
                },
                {
                    "id": "head_turret",
                    "parent": "base",
                    "pivot": [0, 16, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "housing", "from": [-4.5, 13, -4.5], "to": [4.5, 21, 5.5], "uv": "armor", "front_uv": "face"},
                        {"name": "fin_l", "from": [4.5, 14, -3], "to": [7, 20, 4], "uv": "trim"},
                        {"name": "fin_r", "from": [-7, 14, -3], "to": [-4.5, 20, 4], "uv": "trim"},
                        {"name": "sensor", "from": [-2, 21, -2], "to": [2, 24, 2], "uv": "core"},
                    ],
                },
                {
                    "id": "barrel",
                    "parent": "head_turret",
                    "pivot": [0, 17, 5],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "rail_l", "from": [1.2, 15.5, 4], "to": [3.5, 18.5, 13], "uv": "trim"},
                        {"name": "rail_r", "from": [-3.5, 15.5, 4], "to": [-1.2, 18.5, 13], "uv": "trim"},
                        {"name": "muzzle", "from": [-1.2, 16.2, 4], "to": [1.2, 17.8, 14], "uv": "core"},
                    ],
                },
            ],
            "animations": [
                {
                    "id": "scan",
                    "name": "Radar Sweep",
                    "length_ticks": 40,
                    "loop": True,
                    "step_ticks": 5,
                    "keyframes": {
                        "head_turret": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, -45, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 45, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 40, "pos": [0, 0, 0], "rot": [0, -45, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
                {
                    "id": "fire",
                    "name": "Railgun Recoil",
                    "length_ticks": 12,
                    "loop": False,
                    "step_ticks": 2,
                    "keyframes": {
                        "barrel": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "linear"},
                            {"tick": 2, "pos": [0, 0, -3.5], "rot": [0, 0, 0], "scale": [1.08, 1.08, 0.85], "easing": "ease"},
                            {"tick": 12, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                        "head_turret": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "linear"},
                            {"tick": 2, "pos": [0, 0, -1.0], "rot": [-10, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 12, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
            ],
        },
        "blank_cube": {
            "id": "custom_rig",
            "name": "New 3D Rig",
            "scale": 1.0,
            "mount_y_offset": 0.0,
            "bright": False,
            "palette": {"primary": "#222c44", "trim": "#d9a526", "glow": "#38bdf8"},
            "bones": [
                {
                    "id": "root",
                    "parent": "",
                    "pivot": [0, 8, 0],
                    "rotation": [0, 0, 0],
                    "cubes": [
                        {"name": "body", "from": [-6, 0, -6], "to": [6, 12, 6], "uv": "armor", "front_uv": "face"},
                    ],
                },
            ],
            "animations": [
                {
                    "id": "idle",
                    "name": "Idle Bob",
                    "length_ticks": 20,
                    "loop": True,
                    "step_ticks": 5,
                    "keyframes": {
                        "root": [
                            {"tick": 0, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 10, "pos": [0, 3, 0], "rot": [0, 20, 0], "scale": [1, 1, 1], "easing": "ease"},
                            {"tick": 20, "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1], "easing": "ease"},
                        ],
                    },
                },
            ],
        },
    }


# =====================================================================
# Normalization
# =====================================================================

def normalize_model(data: dict, namespace: str) -> dict:
    mid = sanitize_id(data.get("id") or data.get("name") or "custom_rig", "custom_rig")
    name = str(data.get("name") or mid.replace("_", " ").title()).strip()
    scale = max(0.05, min(16.0, float(data.get("scale", 1.0))))
    mount_y_offset = max(-10.0, min(10.0, float(data.get("mount_y_offset", 0.0))))
    bright = bool(data.get("bright", False))
    texture = str(data.get("texture") or f"{namespace}:item/rig_{mid}").strip()
    pal_raw = data.get("palette") or {}
    palette = {
        "primary": str(pal_raw.get("primary") or "#222c44"),
        "trim": str(pal_raw.get("trim") or "#d9a526"),
        "glow": str(pal_raw.get("glow") or "#0ea5e9"),
    }

    bones_out: List[dict] = []
    seen_bones = set()
    for raw_b in data.get("bones") or []:
        if not isinstance(raw_b, dict):
            continue
        bid = sanitize_id(raw_b.get("id") or "bone", "bone")
        if bid in seen_bones:
            continue
        seen_bones.add(bid)
        cubes_out: List[dict] = []
        for raw_c in raw_b.get("cubes") or []:
            if not isinstance(raw_c, dict):
                continue
            f = _vec3(raw_c.get("from"), (-4.0, 0.0, -4.0))
            t = _vec3(raw_c.get("to"), (4.0, 8.0, 4.0))
            # Ensure from <= to on each axis
            c_from = [min(f[i], t[i]) for i in range(3)]
            c_to = [max(f[i], t[i]) for i in range(3)]
            uv = str(raw_c.get("uv") or "armor").strip()
            if uv not in UV_REGIONS:
                uv = "armor"
            front_uv = str(raw_c.get("front_uv") or "").strip()
            if front_uv not in UV_REGIONS:
                front_uv = ""
            cubes_out.append({
                "name": str(raw_c.get("name") or "cube").strip(),
                "from": c_from,
                "to": c_to,
                "uv": uv,
                "front_uv": front_uv,
            })
        bones_out.append({
            "id": bid,
            "parent": sanitize_id(raw_b.get("parent"), "") if raw_b.get("parent") else "",
            "pivot": _vec3(raw_b.get("pivot"), (0.0, 0.0, 0.0)),
            "rotation": _vec3(raw_b.get("rotation"), (0.0, 0.0, 0.0)),
            "cubes": cubes_out,
        })

    if not bones_out:
        bones_out = [
            {
                "id": "root",
                "parent": "",
                "pivot": [0.0, 8.0, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "cubes": [{"name": "body", "from": [-6.0, 0.0, -6.0], "to": [6.0, 12.0, 6.0], "uv": "armor", "front_uv": "face"}],
            }
        ]

    # Clean dangling parent refs
    valid_bids = {b["id"] for b in bones_out}
    for b in bones_out:
        if b["parent"] not in valid_bids or b["parent"] == b["id"]:
            b["parent"] = ""

    anims_out: List[dict] = []
    seen_anims = set()
    for raw_a in data.get("animations") or []:
        if not isinstance(raw_a, dict):
            continue
        aid = sanitize_id(raw_a.get("id") or raw_a.get("name") or "anim", "anim")
        if aid in seen_anims:
            continue
        seen_anims.add(aid)
        length = max(2, min(1200, int(raw_a.get("length_ticks", 20))))
        step = max(1, min(length, int(raw_a.get("step_ticks", 4))))
        loop = bool(raw_a.get("loop", True))
        kf_in = raw_a.get("keyframes") or {}
        kf_out: Dict[str, List[dict]] = {}
        if isinstance(kf_in, dict):
            for bid, klist in kf_in.items():
                if bid not in valid_bids or not isinstance(klist, list):
                    continue
                cleaned_kfs = []
                for k in klist:
                    if not isinstance(k, dict):
                        continue
                    tk = max(0, min(length, int(round(float(k.get("tick", 0))))))
                    easing = str(k.get("easing") or "linear")
                    if easing not in EASINGS:
                        easing = "linear"
                    cleaned_kfs.append({
                        "tick": tk,
                        "pos": _vec3(k.get("pos"), (0.0, 0.0, 0.0)),
                        "rot": _vec3(k.get("rot"), (0.0, 0.0, 0.0)),
                        "scale": _vec3(k.get("scale"), (1.0, 1.0, 1.0)),
                        "easing": easing,
                    })
                cleaned_kfs.sort(key=lambda item: item["tick"])
                if cleaned_kfs:
                    kf_out[bid] = cleaned_kfs
        anims_out.append({
            "id": aid,
            "name": str(raw_a.get("name") or aid.replace("_", " ").title()).strip(),
            "length_ticks": length,
            "loop": loop,
            "step_ticks": step,
            "keyframes": kf_out,
        })

    return {
        "id": mid,
        "name": name,
        "rig_tag": f"{namespace}.rig.{mid}",
        "scale": scale,
        "mount_y_offset": mount_y_offset,
        "bright": bright,
        "texture": texture,
        "palette": palette,
        "bones": bones_out,
        "animations": anims_out,
    }


# =====================================================================
# Resourcepack Per-Bone 3D Model Compiler (1.21.11)
# =====================================================================

def _clamp_mc(v: float) -> float:
    return round(max(-16.0, min(32.0, float(v))), 4)


def _build_bone_model_json(bone: dict, texture_ref: str) -> dict:
    """Build valid 1.21.11 Minecraft JSON model for a single bone, centered on its pivot at [8,8,8].

    Flips X and Z relative to pivot so Minecraft ItemDisplay's internal 180deg Y flip lands every cube
    at its EXACT Rig Space coordinates (+X = Left, +Y = Up, +Z = Forward).
    """
    px, py, pz = bone["pivot"]
    elements = []
    for cube in bone.get("cubes") or []:
        x0, y0, z0 = cube["from"]
        x1, y1, z1 = cube["to"]
        # Rig space relative to bone pivot -> model space centered at [8,8,8] with X/Z negated
        mx0 = _clamp_mc(8.0 - (x1 - px))
        mx1 = _clamp_mc(8.0 - (x0 - px))
        my0 = _clamp_mc(8.0 + (y0 - py))
        my1 = _clamp_mc(8.0 + (y1 - py))
        mz0 = _clamp_mc(8.0 - (z1 - pz))
        mz1 = _clamp_mc(8.0 - (z0 - pz))

        uv = list(UV_REGIONS.get(cube.get("uv", "armor"), (0, 0, 8, 8)))
        f_uv = list(UV_REGIONS.get(cube.get("front_uv") or "", uv)) if cube.get("front_uv") else uv
        # Rig +Z (front) maps to model -Z (`north` face) after the 180deg flip!
        faces = {
            "north": {"uv": f_uv, "texture": "#0"},
            "south": {"uv": uv, "texture": "#0"},
            "east": {"uv": uv, "texture": "#0"},
            "west": {"uv": uv, "texture": "#0"},
            "up": {"uv": uv, "texture": "#0"},
            "down": {"uv": uv, "texture": "#0"},
        }
        elements.append({
            "name": cube.get("name") or "cube",
            "from": [mx0, my0, mz0],
            "to": [mx1, my1, mz1],
            "faces": faces,
        })
    return {
        "credit": "Generated by PackForge v0.5.0 3D Model Studio",
        "textures": {
            "0": texture_ref,
            "particle": texture_ref,
        },
        "elements": elements,
    }


def _transform_snbt(tf: dict) -> str:
    tx, ty, tz = tf["translation"]
    qx, qy, qz, qw = tf["left_rotation"]
    sx, sy, sz = tf["scale"]
    return (
        "transformation:{"
        f"left_rotation:[{_fmt_f(qx)},{_fmt_f(qy)},{_fmt_f(qz)},{_fmt_f(qw)}],"
        "right_rotation:[0.0f,0.0f,0.0f,1.0f],"
        f"translation:[{_fmt_f(tx)},{_fmt_f(ty)},{_fmt_f(tz)}],"
        f"scale:[{_fmt_f(sx)},{_fmt_f(sy)},{_fmt_f(sz)}]"
        "}"
    )


def build_rig_passenger_nbt_list(model: dict, namespace: str) -> List[str]:
    """Build the list of bone `item_display` passenger SNBT compounds in rest pose.

    Shared by BOTH standalone rig `summon.mcfunction` AND Custom Entity binding (`core/entities.py`)!
    """
    mid = model["id"]
    rig_tag = model["rig_tag"]
    rest_pose = evaluate_rig_pose(model, anim=None, tick=0.0)
    passengers: List[str] = []
    for bone in model["bones"]:
        if not bone.get("cubes"):
            continue
        bid = bone["id"]
        model_id = f"{namespace}:rig_{mid}_{bid}"
        tf_snbt = _transform_snbt(rest_pose[bid])
        fields = [
            'id:"minecraft:item_display"',
            f'Tags:["{rig_tag}.bone","{rig_tag}.b.{bid}"]',
            'billboard:"fixed"',
            "teleport_duration:2",
            "interpolation_duration:2",
            tf_snbt,
            f'item:{{id:"minecraft:paper",count:1,components:{{"minecraft:item_model":{json.dumps(model_id)}}}}}',
        ]
        if model.get("bright"):
            fields.append("brightness:{block:15,sky:15}")
        passengers.append("{" + ",".join(fields) + "}")
    return passengers


# =====================================================================
# Datapack + Resourcepack Rig & Animation Compiler
# =====================================================================

def _generate_single_model_artifacts(model: dict, namespace: str) -> dict:
    mid = model["id"]
    rig_tag = model["rig_tag"]
    tex_ref = model["texture"] or f"{namespace}:item/rig_{mid}"
    obj_id = f"{namespace}.anim_id"
    obj_tk = f"{namespace}.anim_tick"

    dp_files: Dict[str, str] = {}
    rp_files: Dict[str, str] = {}
    base_fn_dir = f"datapack/data/{namespace}/function/{INTERNAL_DIR}/models/{mid}"
    base_fn_id = f"{namespace}:{INTERNAL_DIR}/models/{mid}"

    # 1. Per-bone Resourcepack files (items/ + models/item/)
    visible_bones = [b for b in model["bones"] if b.get("cubes")]
    for b in visible_bones:
        bid = b["id"]
        key = f"rig_{mid}_{bid}"
        rp_files[f"resourcepack/assets/{namespace}/items/{key}.json"] = json.dumps(
            {"model": {"type": "minecraft:model", "model": f"{namespace}:item/{key}"}},
            indent=2,
            ensure_ascii=False,
        ) + "\n"
        rp_files[f"resourcepack/assets/{namespace}/models/item/{key}.json"] = json.dumps(
            _build_bone_model_json(b, tex_ref),
            indent=2,
            ensure_ascii=False,
        ) + "\n"

    # 2. Standalone summon.mcfunction (spawns invisible item_display root + all bone passengers!)
    passengers = build_rig_passenger_nbt_list(model, namespace)
    summon_nbt = (
        f'{{Tags:["{rig_tag}","{rig_tag}.standalone"],'
        + "Passengers:[" + ",".join(passengers) + "]}"
    )
    summon_cmd = f"summon minecraft:item_display ~ ~ ~ {summon_nbt}"
    dp_files[f"{base_fn_dir}/summon.mcfunction"] = (
        GENERATED_HEADER
        + f"# Summon 3D Animated Rig: {model['name']} ({namespace}:{mid})\n"
        + summon_cmd + "\n"
    )

    # 3. kill.mcfunction
    dp_files[f"{base_fn_dir}/kill.mcfunction"] = (
        GENERATED_HEADER
        + f"kill @e[tag={rig_tag}.bone]\n"
        + f"kill @e[tag={rig_tag}.standalone]\n"
    )

    # 4. Rest pose reset (`pose_rest.mcfunction` + `stop.mcfunction`)
    rest_pose = evaluate_rig_pose(model, anim=None, tick=0.0)
    rest_lines = [GENERATED_HEADER.rstrip("\n"), f"# Reset {model['name']} to rest pose (run as rig root)"]
    for b in visible_bones:
        bid = b["id"]
        rest_lines.append(
            f"execute on passengers if entity @s[tag={rig_tag}.b.{bid}] run "
            f"data merge entity @s {{start_interpolation:0,interpolation_duration:4,{_transform_snbt(rest_pose[bid])}}}"
        )
    dp_files[f"{base_fn_dir}/pose_rest.mcfunction"] = "\n".join(rest_lines) + "\n"
    dp_files[f"{base_fn_dir}/stop.mcfunction"] = (
        GENERATED_HEADER
        + f"scoreboard players set @s {obj_id} 0\n"
        + f"scoreboard players set @s {obj_tk} 0\n"
        + f"function {base_fn_id}/pose_rest\n"
    )

    # 5. Compile every animation clip into `play_<anim>.mcfunction` + `anim_<anim>/f_<t>.mcfunction`
    step_root_lines = [
        GENERATED_HEADER.rstrip("\n"),
        f"# Animation state machine step for {model['name']} (runs as rig root @s)",
        # Keep bone passengers yaw-synced with the root entity (mob or rotating rig!)
        f"execute rotated as @s on passengers if entity @s[tag={rig_tag}.bone] run rotate @s ~ 0",
    ]
    anim_index_list = []

    for idx, anim in enumerate(model["animations"], start=1):
        aid = anim["id"]
        length = int(anim["length_ticks"])
        step = int(anim["step_ticks"])
        loop = bool(anim["loop"])
        anim_index_list.append({"id": aid, "index": idx, "play_fn": f"{base_fn_id}/play_{aid}"})

        # Compute exact frame schedule ticks (always includes 0, all keyframe ticks, regular step intervals, and length)
        ticks_set = {0, length}
        t_cur = 0
        while t_cur < length:
            ticks_set.add(t_cur)
            t_cur += step
        for klist in (anim.get("keyframes") or {}).values():
            for k in klist:
                tk = int(k["tick"])
                if 0 <= tk <= length:
                    ticks_set.add(tk)
        frame_ticks = sorted(ticks_set)

        # Emit frame functions: on tick `t_i`, interpolate smoothly over `dt = t_{i+1} - t_i` to pose at `t_{i+1}`!
        # Wait: when `play_<anim>` starts at tick 0:
        #   - Tick 0 sets pose(0) instantaneously (interpolation_duration: 1) OR transitions smoothly to pose(t_1) over dt!
        #   - Specifically: on frame tick `f_i` (for i = 0 .. len-2), we target `pose(f_{i+1})` with
        #     `interpolation_duration: (f_{i+1} - f_i)` and `start_interpolation: 0`!
        #   - That means Minecraft starts smoothly interpolating from pose(f_i) -> pose(f_{i+1}) on the EXACT tick `f_i`,
        #     arriving at pose(f_{i+1}) right on tick `f_{i+1}` with ZERO stutter and ZERO frame lag!
        for i in range(len(frame_ticks) - 1):
            t_start = frame_ticks[i]
            t_end = frame_ticks[i + 1]
            dt = max(1, t_end - t_start)
            target_pose = evaluate_rig_pose(model, anim=anim, tick=float(t_end))
            flines = [
                GENERATED_HEADER.rstrip("\n"),
                f"# Clip '{aid}' tick {t_start} -> {t_end} (interp {dt}t)",
            ]
            for b in visible_bones:
                bid = b["id"]
                flines.append(
                    f"execute on passengers if entity @s[tag={rig_tag}.b.{bid}] run "
                    f"data merge entity @s {{start_interpolation:0,interpolation_duration:{dt},{_transform_snbt(target_pose[bid])}}}"
                )
            dp_files[f"{base_fn_dir}/anim_{aid}/f_{t_start}.mcfunction"] = "\n".join(flines) + "\n"

        # Snap to exact starting pose(0) on play_<anim> before tick 0 begins interpolating to t_1
        start_pose = evaluate_rig_pose(model, anim=anim, tick=0.0)
        apply_lines = [
            GENERATED_HEADER.rstrip("\n"),
            f"# Internal apply for '{anim['name']}' (runs as rig root @s)",
            f"scoreboard players set @s {obj_id} {idx}",
            f"scoreboard players set @s {obj_tk} 0",
        ]
        for b in visible_bones:
            bid = b["id"]
            apply_lines.append(
                f"execute on passengers if entity @s[tag={rig_tag}.b.{bid}] run "
                f"data merge entity @s {{start_interpolation:0,interpolation_duration:1,{_transform_snbt(start_pose[bid])}}}"
            )
        dp_files[f"{base_fn_dir}/anim_{aid}/apply.mcfunction"] = "\n".join(apply_lines) + "\n"

        # Smart wrapper: works BOTH when called as the rig/entity (@s) AND directly from player chat!
        dp_files[f"{base_fn_dir}/play_{aid}.mcfunction"] = (
            GENERATED_HEADER
            + f"# Play animation '{anim['name']}' (works as rig root @s OR directly from player chat)\n"
            + f"execute if entity @s[tag={rig_tag}] run function {base_fn_id}/anim_{aid}/apply\n"
            + f"execute unless entity @s[tag={rig_tag}] as @e[tag={rig_tag},sort=nearest,limit=1] run function {base_fn_id}/anim_{aid}/apply\n"
        )

        # Dispatcher function for this clip
        clip_step_lines = [GENERATED_HEADER.rstrip("\n"), f"# Dispatch clip '{aid}' (length {length}t, loop={loop})"]
        for i in range(len(frame_ticks) - 1):
            t_start = frame_ticks[i]
            clip_step_lines.append(
                f"execute if score @s {obj_tk} matches {t_start} run function {base_fn_id}/anim_{aid}/f_{t_start}"
            )
        clip_step_lines.append(f"scoreboard players add @s {obj_tk} 1")
        if loop:
            clip_step_lines.append(
                f"execute if score @s {obj_tk} matches {length}.. run scoreboard players set @s {obj_tk} 0"
            )
        else:
            clip_step_lines.append(
                f"execute if score @s {obj_tk} matches {length}.. run scoreboard players set @s {obj_id} 0"
            )
        dp_files[f"{base_fn_dir}/anim_{aid}/step.mcfunction"] = "\n".join(clip_step_lines) + "\n"

        step_root_lines.append(
            f"execute if score @s {obj_id} matches {idx} run function {base_fn_id}/anim_{aid}/step"
        )

    # Automatic Idle <-> Walk locomotion state machine (when model defines both `idle` and `walk` clips!)
    idle_meta = next((a for a in anim_index_list if a["id"] == "idle"), None)
    walk_meta = next((a for a in anim_index_list if a["id"] == "walk"), None)
    extra_load_lines: List[str] = []
    if idle_meta and walk_meta:
        obj_pos = f"{namespace}.anim_pos"
        obj_px = f"{namespace}.prev_x"
        obj_pz = f"{namespace}.prev_z"
        obj_icd = f"{namespace}.idle_cd"
        extra_load_lines = [
            f"scoreboard objectives add {obj_pos} dummy",
            f"scoreboard objectives add {obj_px} dummy",
            f"scoreboard objectives add {obj_pz} dummy",
            f"scoreboard objectives add {obj_icd} dummy",
        ]
        loco_lines = [
            GENERATED_HEADER.rstrip("\n"),
            f"# Auto Idle <-> Walk Locomotion for {model['name']} (never interrupts action clips like attack!)",
            f"execute store result score #pf_cx {obj_pos} run data get entity @s Pos[0] 1000",
            f"execute store result score #pf_cz {obj_pos} run data get entity @s Pos[2] 1000",
            f"execute unless score @s {obj_px} matches -2147483648..2147483647 run scoreboard players operation @s {obj_px} = #pf_cx {obj_pos}",
            f"execute unless score @s {obj_pz} matches -2147483648..2147483647 run scoreboard players operation @s {obj_pz} = #pf_cz {obj_pos}",
            f"scoreboard players operation #pf_dx {obj_pos} = #pf_cx {obj_pos}",
            f"scoreboard players operation #pf_dx {obj_pos} -= @s {obj_px}",
            f"scoreboard players operation #pf_dz {obj_pos} = #pf_cz {obj_pos}",
            f"scoreboard players operation #pf_dz {obj_pos} -= @s {obj_pz}",
            f"scoreboard players operation @s {obj_px} = #pf_cx {obj_pos}",
            f"scoreboard players operation @s {obj_pz} = #pf_cz {obj_pos}",
            f"scoreboard players set #pf_mv {obj_pos} 0",
            f"execute if score #pf_dx {obj_pos} matches 15.. run scoreboard players set #pf_mv {obj_pos} 1",
            f"execute if score #pf_dx {obj_pos} matches ..-15 run scoreboard players set #pf_mv {obj_pos} 1",
            f"execute if score #pf_dz {obj_pos} matches 15.. run scoreboard players set #pf_mv {obj_pos} 1",
            f"execute if score #pf_dz {obj_pos} matches ..-15 run scoreboard players set #pf_mv {obj_pos} 1",
            f"execute if score #pf_mv {obj_pos} matches 1 run scoreboard players set @s {obj_icd} 0",
            f"execute if score #pf_mv {obj_pos} matches 0 run scoreboard players add @s {obj_icd} 1",
            # Transition to WALK when moving and idle/stopped
            f"execute if score #pf_mv {obj_pos} matches 1 if score @s {obj_id} matches 0 run function {base_fn_id}/anim_walk/apply",
            f"execute if score #pf_mv {obj_pos} matches 1 if score @s {obj_id} matches {idle_meta['index']} run function {base_fn_id}/anim_walk/apply",
            # Transition to IDLE when stopped >= 3 ticks (or immediately when stopped after a one-shot action)
            f"execute if score #pf_mv {obj_pos} matches 0 if score @s {obj_id} matches 0 run function {base_fn_id}/anim_idle/apply",
            f"execute if score @s {obj_icd} matches 3.. if score @s {obj_id} matches {walk_meta['index']} run function {base_fn_id}/anim_idle/apply",
        ]
        dp_files[f"{base_fn_dir}/locomotion_step.mcfunction"] = "\n".join(loco_lines) + "\n"
        # Insert locomotion check right after yaw-sync in step_root!
        step_root_lines.insert(
            3,
            f"execute if entity @s[tag={rig_tag}.auto_loco] run function {base_fn_id}/locomotion_step",
        )

    dp_files[f"{base_fn_dir}/step_root.mcfunction"] = "\n".join(step_root_lines) + "\n"

    # Shared has_vehicle predicate for zero-leak orphan bone cleanup
    dp_files[f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/models/has_vehicle.json"] = json.dumps(
        {
            "condition": "minecraft:entity_properties",
            "entity": "this",
            "predicate": {"vehicle": {}},
        },
        indent=2,
        ensure_ascii=False,
    ) + "\n"

    load_lines = [
        f"scoreboard objectives add {obj_id} dummy",
        f"scoreboard objectives add {obj_tk} dummy",
    ] + extra_load_lines
    tick_lines = [
        f"execute as @e[tag={rig_tag}] run function {base_fn_id}/step_root",
        f"execute as @e[tag={rig_tag}.bone] unless predicate {namespace}:{INTERNAL_DIR}/models/has_vehicle run kill @s",
    ]

    return {
        "model": model,
        "summon_command": summon_cmd,
        "summon_function_id": f"{base_fn_id}/summon",
        "kill_function_id": f"{base_fn_id}/kill",
        "stop_function_id": f"{base_fn_id}/stop",
        "animations_meta": anim_index_list,
        "load_lines": load_lines,
        "tick_lines": tick_lines,
        "datapack_files": dp_files,
        "resourcepack_files": rp_files,
    }


# =====================================================================
# Persistence & Project Compilation
# =====================================================================

def list_models(fs: BaseFS, namespace: str) -> List[dict]:
    out: List[dict] = []
    for path in fs.list_files(f"{META_DIR}/models"):
        if not path.endswith(".json"):
            continue
        try:
            raw = json.loads(fs.read_text(path))
            if isinstance(raw, dict):
                m = normalize_model(raw, namespace)
                m["summon_function_id"] = f"{namespace}:{INTERNAL_DIR}/models/{m['id']}/summon"
                out.append(m)
        except Exception:
            continue
    out.sort(key=lambda m: m["id"])
    return out


def get_model_by_id(fs: BaseFS, model_id: str, namespace: str) -> Optional[dict]:
    mid = sanitize_id(model_id, "")
    if not mid:
        return None
    p = f"{META_DIR}/models/{mid}.json"
    if not fs.is_file(p):
        return None
    try:
        return normalize_model(json.loads(fs.read_text(p)), namespace)
    except Exception:
        return None


def save_model_meta(fs: BaseFS, model_data: dict, namespace: str) -> dict:
    m = normalize_model(model_data, namespace)
    fs.write_text(f"{META_DIR}/models/{m['id']}.json", json.dumps(m, indent=2, ensure_ascii=False) + "\n")

    # Auto-generate crisp 64x64 texture atlas if missing
    tex = m["texture"]
    if ":" in tex:
        tex_ns, tex_rel = tex.split(":", 1)
        tex_path = f"resourcepack/assets/{tex_ns}/textures/{tex_rel}.png"
        if not fs.is_file(tex_path):
            pal = m["palette"]
            fs.write_bytes(
                tex_path,
                make_rig_atlas_png(pal["primary"], pal["trim"], pal["glow"]),
            )
    m["summon_function_id"] = f"{namespace}:{INTERNAL_DIR}/models/{m['id']}/summon"
    return m


def regenerate_model_atlas(fs: BaseFS, model_id: str, palette: dict, namespace: str) -> dict:
    m = get_model_by_id(fs, model_id, namespace)
    mid = sanitize_id(model_id, "custom_rig")
    tex = (m["texture"] if m else f"{namespace}:item/rig_{mid}")
    tex_ns, tex_rel = tex.split(":", 1) if ":" in tex else (namespace, f"item/rig_{mid}")
    tex_path = f"resourcepack/assets/{tex_ns}/textures/{tex_rel}.png"
    fs.write_bytes(
        tex_path,
        make_rig_atlas_png(
            str(palette.get("primary") or "#222c44"),
            str(palette.get("trim") or "#d9a526"),
            str(palette.get("glow") or "#0ea5e9"),
        ),
    )
    return {"id": f"{tex_ns}:{tex_rel}", "path": tex_path}


def delete_model_meta(fs: BaseFS, model_id: str) -> None:
    mid = sanitize_id(model_id, "")
    p = f"{META_DIR}/models/{mid}.json"
    if mid and fs.is_file(p):
        fs.delete(p)


def preview_model(model_data: dict, namespace: str) -> dict:
    m = normalize_model(model_data, namespace)
    return _generate_single_model_artifacts(m, namespace)


def compile_all_models(fs: BaseFS, namespace: str) -> Tuple[List[str], List[str], List[str]]:
    """Compile all `.mcide/models/*.json` into `_mcide/models/` DP + RP per-bone models.

    Returns (load_lines, tick_lines, written_paths).
    """
    models = list_models(fs, namespace)
    expected_dp: Dict[str, str] = {}
    expected_rp: Dict[str, str] = {}
    load_lines: List[str] = []
    tick_lines: List[str] = []
    seen_load = set()

    for m in models:
        art = _generate_single_model_artifacts(m, namespace)
        expected_dp.update(art["datapack_files"])
        expected_rp.update(art["resourcepack_files"])
        for ln in art["load_lines"]:
            if ln not in seen_load:
                seen_load.add(ln)
                load_lines.append(ln)
        tick_lines.extend(art["tick_lines"])

    managed_dp_prefixes = [
        f"datapack/data/{namespace}/function/{INTERNAL_DIR}/models",
        f"datapack/data/{namespace}/predicate/{INTERNAL_DIR}/models",
    ]
    for pfx in managed_dp_prefixes:
        for existing in fs.list_files(pfx):
            if existing not in expected_dp:
                fs.delete(existing)

    # Also prune stale RP per-bone rig files (`items/rig_*` and `models/item/rig_*`)
    for rp_pfx in (
        f"resourcepack/assets/{namespace}/items",
        f"resourcepack/assets/{namespace}/models/item",
    ):
        for existing in fs.list_files(rp_pfx):
            fname = existing.split("/")[-1]
            if fname.startswith("rig_") and fname.endswith(".json") and existing not in expected_rp:
                fs.delete(existing)

    written: List[str] = []
    for path, content in sorted(expected_dp.items()):
        fs.write_text(path, content)
        written.append(path)
    for path, content in sorted(expected_rp.items()):
        fs.write_text(path, content)
        written.append(path)

    return load_lines, tick_lines, written


def get_model_studio_schema() -> dict:
    return {
        "uv_regions": list(UV_REGIONS.keys()),
        "easings": EASINGS,
        "mount_presets": MOUNT_PRESETS,
        "presets": [
            {"id": k, "name": v["name"], "bones": len(v["bones"]), "animations": len(v["animations"])}
            for k, v in get_rig_presets().items()
        ],
    }
