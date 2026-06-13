"""Export a processed FreeMoCap recording to a Blender .blend file locally."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
SESSIONS_DIR = REPO_ROOT / "freemocap" / "sessions"
RECORDINGS_DIR = SESSIONS_DIR / "recording_sessions"
MODAL_RESULTS_DIR = SESSIONS_DIR / "modal_results"

REQUIRED_NPY = (
    "mediapipe_body_3d_xyz.npy",
    "mediapipe_right_hand_3d_xyz.npy",
    "mediapipe_left_hand_3d_xyz.npy",
    "mediapipe_face_3d_xyz.npy",
)
REQUIRED_CENTER_OF_MASS = (
    "mediapipe_total_body_center_of_mass_xyz.npy",
    "mediapipe_segmentCOM_frame_joint_xyz.npy",
)
REQUIRED_RAW = ("mediapipe_3dData_numFrames_numTrackedPoints_reprojectionError.npy",)


def resolve_recording_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        for candidate in (RECORDINGS_DIR / path, MODAL_RESULTS_DIR / path, SESSIONS_DIR / path):
            if candidate.exists():
                return candidate.resolve()
        path = (RECORDINGS_DIR / path).resolve()
    return path.resolve()


def csv_to_npy(csv_path: Path, npy_path: Path) -> None:
    frame = pd.read_csv(csv_path)
    values = frame.to_numpy(dtype=np.float64)
    landmarks = values.shape[1] // 3
    np.save(npy_path, values.reshape(values.shape[0], landmarks, 3))


def ensure_export_inputs(recording_path: Path) -> list[str]:
    output_data = recording_path / "output_data"
    if not output_data.exists():
        raise FileNotFoundError(
            f"No output_data/ in {recording_path}. "
            "Run Process Motion Capture in FreeMoCap (or ./bin/hulda freemocap-process) before exporting."
        )

    created: list[str] = []
    for npy_name in REQUIRED_NPY:
        npy_path = output_data / npy_name
        if npy_path.exists():
            continue
        csv_path = output_data / npy_name.replace(".npy", ".csv")
        if csv_path.exists():
            csv_to_npy(csv_path, npy_path)
            created.append(str(npy_path.relative_to(recording_path)))
            continue
        raise FileNotFoundError(
            f"Missing {npy_path.name}. Process the recording first; export needs processed skeleton data."
        )

    center_of_mass = output_data / "center_of_mass"
    for npy_name in REQUIRED_CENTER_OF_MASS:
        npy_path = center_of_mass / npy_name
        if not npy_path.exists():
            raise FileNotFoundError(
                f"Missing {npy_path}. Re-run full processing; center-of-mass data cannot be rebuilt from CSV."
            )

    raw_data = output_data / "raw_data"
    reproj = raw_data / REQUIRED_RAW[0]
    if not reproj.exists():
        legacy = raw_data / "mediapipe3dData_numFrames_numTrackedPoints_reprojectionError.npy"
        if legacy.exists():
            reproj = legacy
        else:
            raise FileNotFoundError(
                f"Missing reprojection error data under {raw_data}. Re-run full processing before export."
            )

    return created


def export_recording(recording_path: Path, blend_path: Path | None = None) -> Path:
    recording_path = recording_path.resolve()
    blend_path = (blend_path or recording_path / f"{recording_path.name}_freemocap.blend").resolve()

    created = ensure_export_inputs(recording_path)
    if created:
        print(f"Synthesized {len(created)} missing .npy file(s) from CSV")

    from freemocap.core_processes.export_data.blender_stuff.export_to_blender.export_to_blender import (
        export_to_blender,
    )
    from freemocap.core_processes.export_data.blender_stuff.get_best_guess_of_blender_path import (
        get_best_guess_of_blender_path,
    )

    blender_exe = get_best_guess_of_blender_path()
    if not Path(blender_exe).exists():
        raise FileNotFoundError(f"Blender executable not found: {blender_exe}")

    export_to_blender(
        recording_folder_path=recording_path,
        blender_file_path=blend_path,
        blender_exe_path=blender_exe,
    )

    if not blend_path.exists() or blend_path.stat().st_size == 0:
        raise RuntimeError(f"Blender export did not create {blend_path}")

    return blend_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "recording",
        help="Recording folder name or path (recording_sessions/, modal_results/, or absolute)",
    )
    parser.add_argument(
        "--out",
        help="Output .blend path (default: <recording>/<name>_freemocap.blend)",
    )
    args = parser.parse_args()

    recording_path = resolve_recording_path(args.recording)
    if not recording_path.exists():
        print(f"error: recording folder not found: {recording_path}", file=sys.stderr)
        return 1

    blend_path = Path(args.out).expanduser().resolve() if args.out else None
    try:
        result = export_recording(recording_path, blend_path)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
