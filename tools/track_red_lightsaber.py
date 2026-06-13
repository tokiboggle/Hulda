import json
from pathlib import Path

import cv2
import numpy as np


REPO = Path("/Users/tokij.stroem/Projects/the-winds-of-hulda")
VIDEO_PATH = Path("/Users/tokij.stroem/Downloads/IMG_7569.mov")
RECORDING = REPO / "freemocap/sessions/recording_sessions/session_imports_2026-06-05/recording_IMG_7569"
OUT_PATH = RECORDING / "prop_tracking_red_lightsaber.json"

BODY_NPY = RECORDING / "output_data/mediapipe_body_3d_xyz.npy"
RAW_2D_NPY = RECORDING / "output_data/raw_data/mediapipe_2dData_numCams_numFrames_numTrackedPoints_pixelXY.npy"

LEFT_WRIST = 15
RIGHT_WRIST = 16
LANDMARKS_FOR_AFFINE = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]


def red_mask(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.bitwise_or(
        cv2.inRange(hsv, (0, 90, 70), (12, 255, 255)),
        cv2.inRange(hsv, (168, 90, 70), (179, 255, 255)),
    )
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return mask


def fit_pixel_to_source(pixel_points, source_points):
    design = np.column_stack([pixel_points[:, 0], pixel_points[:, 1], np.ones(len(pixel_points))])
    coeff, *_ = np.linalg.lstsq(design, source_points, rcond=None)
    return coeff


def pixel_to_source(point, coeff):
    x, y = point
    return np.array([x, y, 1.0], dtype=np.float64) @ coeff


def line_from_roi(mask, wrist_pixel):
    ys, xs = np.where(mask > 0)
    if len(xs) < 8:
        return None

    points = np.column_stack([xs, ys]).astype(np.float32)
    delta = points - wrist_pixel.astype(np.float32)
    dist = np.linalg.norm(delta, axis=1)
    # Keep the hand-local red signal and avoid red floor/background strips.
    keep = (
        (dist < 330.0)
        & (points[:, 1] > wrist_pixel[1] - 330.0)
        & (points[:, 1] < wrist_pixel[1] + 120.0)
        & (points[:, 0] > 80.0)
    )
    points = points[keep]
    if len(points) < 20:
        return None

    mean, eigvec, eigval = cv2.PCACompute2(points, mean=None)
    axis = eigvec[0]
    projected = (points - mean[0]) @ axis
    min_point = mean[0] + axis * projected.min()
    max_point = mean[0] + axis * projected.max()
    length = float(np.linalg.norm(max_point - min_point))
    elongation = float(eigval[0, 0] / max(eigval[1, 0], 1e-6))
    if length < 20.0:
        return None

    if np.linalg.norm(min_point - wrist_pixel) <= np.linalg.norm(max_point - wrist_pixel):
        handle_pixel, tip_pixel = min_point, max_point
    else:
        handle_pixel, tip_pixel = max_point, min_point

    score = length + min(len(points), 400) * 0.08 + min(elongation, 100.0) * 0.8
    return {
        "handle_pixel": handle_pixel.astype(float),
        "tip_pixel": tip_pixel.astype(float),
        "length_pixels": length,
        "elongation": elongation,
        "point_count": int(len(points)),
        "score": float(score),
    }


def interpolate_missing(frames):
    good_indices = [i for i, frame in enumerate(frames) if frame["tracked"]]
    if not good_indices:
        return frames

    for i, frame in enumerate(frames):
        if frame["tracked"]:
            continue
        previous = max((idx for idx in good_indices if idx < i), default=None)
        following = min((idx for idx in good_indices if idx > i), default=None)
        if previous is None:
            replacement = frames[following]
            alpha = 1.0
        elif following is None:
            replacement = frames[previous]
            alpha = 0.0
        else:
            before = frames[previous]
            after = frames[following]
            alpha = (i - previous) / (following - previous)
            replacement = {
                "side": before["side"],
                "tip_source_xz": (
                    (1.0 - alpha) * np.array(before["tip_source_xz"])
                    + alpha * np.array(after["tip_source_xz"])
                ).tolist(),
            }
        frame["side"] = replacement["side"]
        frame["tip_source_xz"] = replacement["tip_source_xz"]
        frame["interpolated"] = True
    return frames


def main():
    body = np.load(BODY_NPY)
    raw_2d = np.load(RAW_2D_NPY)[0]
    target_frames = body.shape[0]

    cap = cv2.VideoCapture(str(VIDEO_PATH))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open {VIDEO_PATH}")
    source_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    source_fps = float(cap.get(cv2.CAP_PROP_FPS))

    tracked_frames = []
    side_counts = {"left": 0, "right": 0}

    for target_frame in range(target_frames):
        source_frame = round(target_frame * (source_frames - 1) / max(target_frames - 1, 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, source_frame)
        ok, frame = cap.read()
        if not ok:
            tracked_frames.append({"frame": target_frame + 1, "tracked": False})
            continue

        pixel_points = raw_2d[target_frame, LANDMARKS_FOR_AFFINE, :2]
        source_points = body[target_frame, LANDMARKS_FOR_AFFINE][:, [0, 2]]
        valid = np.isfinite(pixel_points).all(axis=1) & np.isfinite(source_points).all(axis=1)
        if valid.sum() < 4:
            tracked_frames.append({"frame": target_frame + 1, "tracked": False})
            continue
        coeff = fit_pixel_to_source(pixel_points[valid], source_points[valid])

        mask = red_mask(frame)
        candidates = []
        for side, landmark_index in (("left", LEFT_WRIST), ("right", RIGHT_WRIST)):
            wrist_pixel = raw_2d[target_frame, landmark_index, :2]
            result = line_from_roi(mask, wrist_pixel)
            if result is None:
                continue
            result["side"] = side
            result["wrist_pixel"] = wrist_pixel.astype(float)
            candidates.append(result)

        if not candidates:
            tracked_frames.append({"frame": target_frame + 1, "source_frame": source_frame, "tracked": False})
            continue

        best = max(candidates, key=lambda item: item["score"])
        side_counts[best["side"]] += 1
        tip_source_xz = pixel_to_source(best["tip_pixel"], coeff)

        tracked_frames.append(
            {
                "frame": target_frame + 1,
                "source_frame": source_frame,
                "tracked": True,
                "interpolated": False,
                "side": best["side"],
                "wrist_pixel": best["wrist_pixel"].tolist(),
                "tip_pixel": best["tip_pixel"].tolist(),
                "tip_source_xz": tip_source_xz.astype(float).tolist(),
                "length_pixels": best["length_pixels"],
                "score": best["score"],
            }
        )

    cap.release()
    tracked_frames = interpolate_missing(tracked_frames)

    payload = {
        "source_video": str(VIDEO_PATH),
        "recording": str(RECORDING),
        "source_frames": source_frames,
        "source_fps": source_fps,
        "target_frames": target_frames,
        "side_counts": side_counts,
        "frames": tracked_frames,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2))
    print(
        {
            "output": str(OUT_PATH),
            "tracked": sum(1 for frame in tracked_frames if frame.get("tracked")),
            "interpolated": sum(1 for frame in tracked_frames if frame.get("interpolated")),
            "side_counts": side_counts,
        }
    )


if __name__ == "__main__":
    main()
