"""Body and facial measurement extraction from a single image using MediaPipe."""
from __future__ import annotations

import math
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np

# ── MediaPipe solution handles ────────────────────────────────────────────────
_pose = mp.solutions.pose
_face_mesh = mp.solutions.face_mesh

# MediaPipe Pose landmark indices used for body measurements
_LM = _pose.PoseLandmark


def _dist(a, b, w: int, h: int) -> float:
    """Pixel distance between two normalised landmarks."""
    return math.hypot((a.x - b.x) * w, (a.y - b.y) * h)


def _midpoint(a, b):
    class _P:
        x = (a.x + b.x) / 2
        y = (a.y + b.y) / 2
        z = (a.z + b.z) / 2
        visibility = min(a.visibility, b.visibility)
    return _P()


def _avg_color_at(img_bgr: np.ndarray, x: int, y: int, radius: int = 6) -> tuple[int, int, int]:
    """Mean BGR colour in a small circle patch, clamped to image bounds."""
    h, w = img_bgr.shape[:2]
    x1, y1 = max(0, x - radius), max(0, y - radius)
    x2, y2 = min(w, x + radius), min(h, y + radius)
    patch = img_bgr[y1:y2, x1:x2]
    if patch.size == 0:
        return (0, 0, 0)
    mean = patch.reshape(-1, 3).mean(axis=0)
    return (int(mean[0]), int(mean[1]), int(mean[2]))


def _bgr_to_label(b: int, g: int, r: int) -> str:
    """Very rough colour label from BGR values."""
    hsv_img = np.uint8([[[b, g, r]]])
    hsv = cv2.cvtColor(hsv_img, cv2.COLOR_BGR2HSV)[0][0]
    h, s, v = int(hsv[0]), int(hsv[1]), int(hsv[2])
    if v < 50:
        return "black"
    if s < 40:
        return "gray" if v < 180 else "white"
    if h < 15 or h >= 165:
        return "brown" if v < 130 else "red"
    if h < 30:
        return "brown"
    if h < 85:
        return "green"
    if h < 130:
        return "blue"
    return "other"


# ── Facial feature extraction ─────────────────────────────────────────────────

# FaceMesh landmark indices for key regions
_LEFT_IRIS   = [469, 470, 471, 472]
_RIGHT_IRIS  = [474, 475, 476, 477]
_LEFT_BROW   = [70, 63, 105, 66, 107, 55, 65]
_RIGHT_BROW  = [336, 296, 334, 293, 300, 285, 295]
_LEFT_EYE    = [33, 160, 158, 133, 153, 144]
_RIGHT_EYE   = [362, 385, 387, 263, 373, 380]


def _face_measurements(lm_list, img_bgr: np.ndarray, w: int, h: int) -> dict:
    def px(idx):
        l = lm_list[idx]
        return int(l.x * w), int(l.y * h)

    def norm_dist(a_idx, b_idx):
        la, lb = lm_list[a_idx], lm_list[b_idx]
        return math.hypot((la.x - lb.x) * w, (la.y - lb.y) * h)

    # Eye colour — sample iris centre
    left_iris_centre  = (
        int(np.mean([lm_list[i].x for i in _LEFT_IRIS])  * w),
        int(np.mean([lm_list[i].y for i in _LEFT_IRIS])  * h),
    )
    right_iris_centre = (
        int(np.mean([lm_list[i].x for i in _RIGHT_IRIS]) * w),
        int(np.mean([lm_list[i].y for i in _RIGHT_IRIS]) * h),
    )
    left_bgr  = _avg_color_at(img_bgr, *left_iris_centre,  radius=4)
    right_bgr = _avg_color_at(img_bgr, *right_iris_centre, radius=4)

    # Eyebrow thickness (height of brow region in pixels, normalised to inter-eye dist)
    inter_eye = norm_dist(33, 263)
    left_brow_h  = max(norm_dist(_LEFT_BROW[0],  _LEFT_BROW[-1]),  1)
    right_brow_h = max(norm_dist(_RIGHT_BROW[0], _RIGHT_BROW[-1]), 1)
    brow_thickness_norm = round(((left_brow_h + right_brow_h) / 2) / max(inter_eye, 1), 3)

    # Face width / height ratio
    face_w = norm_dist(234, 454)   # cheek to cheek
    face_h = norm_dist(10, 152)    # forehead to chin
    face_ratio = round(face_w / max(face_h, 1), 3)

    return {
        "eye_color_left":  _bgr_to_label(*left_bgr),
        "eye_color_right": _bgr_to_label(*right_bgr),
        "eyebrow_thickness_normalised": brow_thickness_norm,
        "face_width_height_ratio": face_ratio,
        "inter_eye_distance_px": round(inter_eye, 1),
    }


# ── Body measurement extraction ───────────────────────────────────────────────

def _body_measurements(lm, img_bgr: np.ndarray, w: int, h: int) -> dict:
    """
    Derive proportional body measurements from 33 MediaPipe Pose landmarks.

    All pixel distances are relative to torso_height so they are
    independent of the subject's distance from the camera.  Absolute
    centimetre estimates use the average human torso height (~52 cm from
    shoulder to hip) as a scale reference and should be treated as rough
    approximations only.
    """

    def d(a, b):
        return _dist(lm[a], lm[b], w, h)

    shoulder_l  = lm[_LM.LEFT_SHOULDER]
    shoulder_r  = lm[_LM.RIGHT_SHOULDER]
    hip_l       = lm[_LM.LEFT_HIP]
    hip_r       = lm[_LM.RIGHT_HIP]
    knee_l      = lm[_LM.LEFT_KNEE]
    knee_r      = lm[_LM.RIGHT_KNEE]
    ankle_l     = lm[_LM.LEFT_ANKLE]
    ankle_r     = lm[_LM.RIGHT_ANKLE]

    mid_shoulder = _midpoint(shoulder_l, shoulder_r)
    mid_hip      = _midpoint(hip_l, hip_r)

    shoulder_width_px = d(_LM.LEFT_SHOULDER, _LM.RIGHT_SHOULDER)
    hip_width_px      = d(_LM.LEFT_HIP,      _LM.RIGHT_HIP)
    torso_height_px   = _dist(mid_shoulder, mid_hip, w, h)

    # Leg segments
    thigh_l_px = d(_LM.LEFT_HIP,  _LM.LEFT_KNEE)
    thigh_r_px = d(_LM.RIGHT_HIP, _LM.RIGHT_KNEE)
    calf_l_px  = d(_LM.LEFT_KNEE, _LM.LEFT_ANKLE)
    calf_r_px  = d(_LM.RIGHT_KNEE, _LM.RIGHT_ANKLE)

    leg_length_px = ((thigh_l_px + thigh_r_px + calf_l_px + calf_r_px) / 2)

    # Waist estimated at ~40% down from shoulder midpoint to hip midpoint
    # (empirically ~navel level from standard anthropometric charts)
    waist_fraction   = 0.40
    waist_y_norm     = mid_shoulder.y + waist_fraction * (mid_hip.y - mid_shoulder.y)
    # Horizontal span at waist level: interpolate between shoulder and hip widths
    waist_width_px   = shoulder_width_px + waist_fraction * (hip_width_px - shoulder_width_px)

    # Bust estimated at ~15% down from shoulder midpoint (below armpits)
    bust_fraction    = 0.15
    bust_width_px    = shoulder_width_px * 0.98   # just below shoulders

    # Scale factor: assume average torso ~52 cm
    REF_TORSO_CM = 52.0
    px_per_cm = torso_height_px / REF_TORSO_CM if torso_height_px > 0 else 1.0

    def px_to_cm(px):
        return round(px / px_per_cm, 1)

    # Circumferences: approximate limb cross-section as ellipse;
    # depth ≈ 0.65 × frontal width for typical body segments.
    def circ_cm(frontal_px, depth_ratio=0.65):
        a = px_to_cm(frontal_px) / 2
        b = a * depth_ratio
        return round(math.pi * (3*(a+b) - math.sqrt((3*a+b)*(a+3*b))), 1)  # Ramanujan approx

    shoulder_width_cm = px_to_cm(shoulder_width_px)
    hip_width_cm      = px_to_cm(hip_width_px)
    waist_width_cm    = px_to_cm(waist_width_px)
    bust_width_cm     = px_to_cm(bust_width_px)

    bust_circ         = circ_cm(bust_width_px,  depth_ratio=0.70)
    waist_circ        = circ_cm(waist_width_px, depth_ratio=0.60)
    hip_circ          = circ_cm(hip_width_px,   depth_ratio=0.65)

    thigh_avg_px      = (thigh_l_px + thigh_r_px) / 2
    calf_avg_px       = (calf_l_px  + calf_r_px)  / 2

    # Breast volume estimate (per-side):
    # Use the simplified Kalbhen formula: V ≈ (π/6) × w² × d
    # where w = half-bust frontal width, d ≈ 0.20 × bust frontal width.
    bust_half_cm = bust_width_cm / 2
    bust_depth_cm = bust_width_cm * 0.20
    breast_volume_ml = round((math.pi / 6) * (bust_half_cm ** 2) * bust_depth_cm, 0)

    # BWH in inches (industry standard)
    IN = 2.54
    bwh = [round(bust_circ / IN, 1), round(waist_circ / IN, 1), round(hip_circ / IN, 1)]

    # Rough height estimate
    total_height_px = (
        _dist(mid_shoulder, _midpoint(ankle_l, ankle_r), w, h)
        + shoulder_width_px * 0.10   # head fraction above shoulder
    )
    height_cm = px_to_cm(total_height_px)

    # BMI needs weight — estimate from volume proxy
    # Very rough: assume body volume ∝ height × shoulder_w × hip_w, density ~985 kg/m³
    vol_proxy_m3 = (height_cm / 100) * (shoulder_width_cm / 100) * (hip_width_cm / 100) * 0.35
    weight_kg = round(vol_proxy_m3 * 985, 1)
    bmi = round(weight_kg / ((height_cm / 100) ** 2), 1) if height_cm > 0 else None

    return {
        "estimated_height_cm":      round(height_cm, 1),
        "shoulder_width_cm":        round(shoulder_width_cm, 1),
        "hip_width_cm":             round(hip_width_cm, 1),
        "bust_circumference_cm":    bust_circ,
        "waist_circumference_cm":   waist_circ,
        "hip_circumference_cm":     hip_circ,
        "bwh_inches":               bwh,
        "breast_volume_ml_per_side": int(breast_volume_ml),
        "thigh_length_cm":          px_to_cm(thigh_avg_px),
        "calf_length_cm":           px_to_cm(calf_avg_px),
        "estimated_weight_kg":      weight_kg,
        "estimated_bmi":            bmi,
        "scale_note": "Absolute values calibrated to average 52 cm torso; treat as estimates.",
    }


# ── Public entry point ────────────────────────────────────────────────────────

def extract_measurements(image_bytes: bytes) -> dict:
    """
    Process raw image bytes and return a measurements dict.

    Raises ValueError if the image cannot be decoded or no pose is detected.
    """
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise ValueError("Could not decode image — unsupported format or corrupt data.")

    h, w = img_bgr.shape[:2]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

    result: dict = {
        "image_size": {"width": w, "height": h},
        "facial_features": None,
        "body_measurements": None,
        "pose_landmarks_detected": False,
        "face_landmarks_detected": False,
    }

    # ── Pose ─────────────────────────────────────────────────────────────────
    with _pose.Pose(
        static_image_mode=True,
        model_complexity=2,
        enable_segmentation=False,
        min_detection_confidence=0.5,
    ) as pose_sol:
        pose_res = pose_sol.process(img_rgb)

    if pose_res.pose_landmarks:
        result["pose_landmarks_detected"] = True
        result["body_measurements"] = _body_measurements(
            pose_res.pose_landmarks.landmark, img_bgr, w, h
        )

    # ── Face Mesh ─────────────────────────────────────────────────────────────
    with _face_mesh.FaceMesh(
        static_image_mode=True,
        refine_landmarks=True,   # enables iris landmarks
        min_detection_confidence=0.5,
    ) as fm_sol:
        face_res = fm_sol.process(img_rgb)

    if face_res.multi_face_landmarks:
        result["face_landmarks_detected"] = True
        result["facial_features"] = _face_measurements(
            face_res.multi_face_landmarks[0].landmark, img_bgr, w, h
        )

    return result
