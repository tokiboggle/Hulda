"""Upload and process FreeMoCap recordings on Modal (headless).

Usage:
  uvx modal run tools/modal_freemocap_process.py --smoke-only --gpu t4

  uvx modal run tools/modal_freemocap_process.py \
      --local-recording-path freemocap/sessions/recording_sessions/recording_IMG_7583 \
      --gpu t4

  uvx modal run tools/modal_freemocap_process.py \
      --skip-upload --remote-name <name_on_volume> --export-blender

  ./bin/hulda freemocap-smoke
  ./bin/hulda freemocap-process recording_IMG_7583 --gpu l4

  --retarget-hulda is legacy/superseded; use native FreeMoCap rig + bind script instead.
"""

from __future__ import annotations

import re
import time
from pathlib import Path, PurePosixPath

import modal


APP_NAME = "hulda-freemocap-process"
VOLUME_NAME = "hulda-freemocap-recordings"
VOLUME_ROOT = Path("/mnt/freemocap")

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = REPO_ROOT / "freemocap" / "sessions" / "modal_results"

app = modal.App(APP_NAME)
recordings_volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install(
        "ffmpeg",
        "libegl1",
        "libgl1",
        "libglib2.0-0",
        "libgomp1",
        "libsm6",
        "libxext6",
        "libxrender1",
    )
    .pip_install("freemocap==1.8.2")
    .env(
        {
            "MPLBACKEND": "Agg",
            "PYTHONUNBUFFERED": "1",
            "QT_QPA_PLATFORM": "offscreen",
        }
    )
)

blender_image = (
    image.apt_install("ca-certificates", "curl", "xz-utils")
    .run_commands(
        "curl -L https://download.blender.org/release/Blender5.1/blender-5.1.2-linux-x64.tar.xz "
        "-o /tmp/blender.tar.xz",
        "mkdir -p /opt/blender",
        "tar -xf /tmp/blender.tar.xz -C /opt/blender --strip-components=1",
        "ln -sf /opt/blender/blender /usr/local/bin/blender",
        "rm /tmp/blender.tar.xz",
        "blender --version",
    )
)


def _safe_name(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._-")
    return safe or "recording"


def _recording_path(recording_name: str) -> Path:
    return VOLUME_ROOT / "recording_sessions" / recording_name


def _summarize_recording(recording_path: Path) -> dict:
    output_data = recording_path / "output_data"
    files = [path for path in recording_path.rglob("*") if path.is_file()]
    output_files = [path for path in output_data.rglob("*") if path.is_file()] if output_data.exists() else []
    return {
        "recording_path": str(recording_path),
        "file_count": len(files),
        "output_file_count": len(output_files),
        "output_files": [str(path.relative_to(recording_path)) for path in output_files[:40]],
    }


def _process_recording(
    recording_name: str,
    run_blender: bool,
    make_jupyter_notebook: bool,
) -> dict:
    from freemocap import __version__ as freemocap_version
    from freemocap.core_processes.process_motion_capture_videos.process_recording_headless import (
        process_recording_headless,
    )
    from freemocap.utilities.get_video_paths import get_video_paths

    recording_path = _recording_path(recording_name)
    synchronized_videos_path = recording_path / "synchronized_videos"
    if not synchronized_videos_path.exists():
        raise FileNotFoundError(
            f"Expected synchronized videos at {synchronized_videos_path}. "
            "Pass the FreeMoCap recording folder, not an arbitrary export folder."
        )

    video_paths = get_video_paths(synchronized_videos_path)
    print(f"FreeMoCap {freemocap_version}")
    print(f"Processing {recording_path}")
    print(f"Found {len(video_paths)} video(s)")

    process_recording_headless(
        recording_path=recording_path,
        path_to_camera_calibration_toml=None,
        path_to_blender_executable=None,
        run_blender=run_blender,
        make_jupyter_notebook=make_jupyter_notebook,
        use_tqdm=True,
    )
    recordings_volume.commit()

    summary = _summarize_recording(recording_path)
    summary["freemocap_version"] = freemocap_version
    summary["video_count"] = len(video_paths)
    summary["status"] = "ok"
    return summary


def _artifact_paths(recording_name: str) -> list[str]:
    recording_path = PurePosixPath("/recording_sessions") / recording_name
    return [
        str(recording_path / f"{recording_name}_freemocap.blend"),
        str(recording_path / "3d_models" / f"{recording_name}.bvh"),
        str(recording_path / "3d_models" / f"{recording_name}.fbx"),
    ]


def _hulda_artifact_path(recording_name: str) -> str:
    return f"/retargeted/{recording_name}/hulda_{recording_name}.blend"


def _export_blender_recording(recording_name: str) -> dict:
    import shutil

    from freemocap.core_processes.export_data.blender_stuff.export_to_blender.export_to_blender import (
        export_to_blender,
    )

    recording_path = _recording_path(recording_name)
    blender_exe = shutil.which("blender")
    if blender_exe is None:
        raise FileNotFoundError("Could not find blender executable in Modal image")

    work_root = Path("/tmp/freemocap_blender_export")
    work_recording = work_root / recording_name
    if work_recording.exists():
        shutil.rmtree(work_recording)
    work_recording.mkdir(parents=True)

    # Blender can be unreliable when saving directly to Modal's mounted volume.
    # Copy only the data needed for export to local container storage first.
    for folder_name in ("output_data", "annotated_videos", "synchronized_videos"):
        source = recording_path / folder_name
        if source.exists():
            shutil.copytree(source, work_recording / folder_name)

    blend_path = work_recording / f"{recording_name}_freemocap.blend"
    export_to_blender(
        recording_folder_path=work_recording,
        blender_file_path=blend_path,
        blender_exe_path=blender_exe,
    )

    if blend_path.exists():
        shutil.copy2(blend_path, recording_path / blend_path.name)

    work_models = work_recording / "3d_models"
    volume_models = recording_path / "3d_models"
    if work_models.exists():
        volume_models.mkdir(parents=True, exist_ok=True)
        for model_path in work_models.iterdir():
            if model_path.is_file() and model_path.suffix.lower() in {".bvh", ".fbx"}:
                shutil.copy2(model_path, volume_models / model_path.name)

    recordings_volume.commit()

    artifacts = _artifact_paths(recording_name)
    return {
        "status": "ok",
        "recording_path": str(recording_path),
        "blender_exe": blender_exe,
        "artifacts": artifacts,
        "existing_artifacts": [
            artifact for artifact in artifacts if (VOLUME_ROOT / artifact.strip("/")).exists()
        ],
    }


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=30 * 60)
def smoke_cpu() -> dict:
    from freemocap import __version__ as freemocap_version

    return {"status": "ok", "freemocap_version": freemocap_version, "runtime": "cpu"}


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=30 * 60, gpu="T4")
def smoke_t4() -> dict:
    from freemocap import __version__ as freemocap_version

    return {"status": "ok", "freemocap_version": freemocap_version, "runtime": "t4"}


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=30 * 60, gpu="L4")
def smoke_l4() -> dict:
    from freemocap import __version__ as freemocap_version

    return {"status": "ok", "freemocap_version": freemocap_version, "runtime": "l4"}


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=6 * 60 * 60)
def process_cpu(recording_name: str, run_blender: bool = False, make_jupyter_notebook: bool = False) -> dict:
    return _process_recording(
        recording_name=recording_name,
        run_blender=run_blender,
        make_jupyter_notebook=make_jupyter_notebook,
    )


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=6 * 60 * 60, gpu="T4")
def process_t4(recording_name: str, run_blender: bool = False, make_jupyter_notebook: bool = False) -> dict:
    return _process_recording(
        recording_name=recording_name,
        run_blender=run_blender,
        make_jupyter_notebook=make_jupyter_notebook,
    )


@app.function(image=image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=6 * 60 * 60, gpu="L4")
def process_l4(recording_name: str, run_blender: bool = False, make_jupyter_notebook: bool = False) -> dict:
    return _process_recording(
        recording_name=recording_name,
        run_blender=run_blender,
        make_jupyter_notebook=make_jupyter_notebook,
    )


@app.function(image=blender_image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=2 * 60 * 60)
def export_blender_cpu(recording_name: str) -> dict:
    return _export_blender_recording(recording_name=recording_name)


@app.function(image=blender_image, volumes={str(VOLUME_ROOT): recordings_volume}, timeout=2 * 60 * 60)
def retarget_hulda_cpu(recording_name: str) -> dict:
    import shutil
    import subprocess
    import textwrap

    base_blend = VOLUME_ROOT / "assets" / "hulda_drawing_sword_obi_mixamo.blend"
    recording_path = _recording_path(recording_name)
    output_path = VOLUME_ROOT / _hulda_artifact_path(recording_name).strip("/")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_base_blend = Path("/tmp/hulda_drawing_sword_obi_mixamo.blend")
    shutil.copy2(base_blend, tmp_base_blend)

    script_path = Path("/tmp/retarget_hulda_from_freemocap.py")
    script_path.write_text(
        textwrap.dedent(
            r'''
            import sys
            from pathlib import Path

            import bpy
            import numpy as np
            from mathutils import Vector

            base_blend = Path(sys.argv[-3])
            recording_path = Path(sys.argv[-2])
            output_path = Path(sys.argv[-1])

            BODY_NPY = recording_path / "output_data" / "mediapipe_body_3d_xyz.npy"
            if not BODY_NPY.exists():
                raise FileNotFoundError(BODY_NPY)

            bpy.ops.wm.open_mainfile(filepath=str(base_blend))
            scene = bpy.context.scene
            armature = bpy.data.objects["Armature"]
            body = np.load(BODY_NPY)
            frame_count = int(body.shape[0])

            # MediaPipe pose landmark indices.
            NOSE = 0
            L_SHOULDER, R_SHOULDER = 11, 12
            L_ELBOW, R_ELBOW = 13, 14
            L_WRIST, R_WRIST = 15, 16
            L_HIP, R_HIP = 23, 24
            L_KNEE, R_KNEE = 25, 26
            L_ANKLE, R_ANKLE = 27, 28

            def bone_world(name):
                return armature.matrix_world @ armature.pose.bones[name].matrix.translation

            scene.frame_set(1)
            bpy.context.view_layer.update()
            target_left_shoulder = bone_world("mixamorig:LeftArm")
            target_right_shoulder = bone_world("mixamorig:RightArm")
            target_hips = bone_world("mixamorig:Hips")
            target_shoulder_width = (target_left_shoulder - target_right_shoulder).length

            first = body[0]
            source_shoulder_width = np.linalg.norm(first[L_SHOULDER] - first[R_SHOULDER])
            scale = target_shoulder_width / source_shoulder_width if source_shoulder_width > 0 else 1.0
            source_origin = (first[L_HIP] + first[R_HIP]) * 0.5

            def convert(point):
                rel = (point - source_origin) * scale
                # FreeMoCap single-camera flattened output has little/no depth.
                # Keep it as a performance plane, with Z as vertical.
                return target_hips + Vector((float(rel[0]), float(rel[1]), float(-rel[2])))

            def new_target(name):
                obj = bpy.data.objects.new(name, None)
                obj.empty_display_type = "SPHERE"
                obj.empty_display_size = 0.06
                scene.collection.objects.link(obj)
                return obj

            targets = {
                "left_wrist": (new_target("FMC_Left_Wrist_Target"), L_WRIST),
                "right_wrist": (new_target("FMC_Right_Wrist_Target"), R_WRIST),
                "left_ankle": (new_target("FMC_Left_Ankle_Target"), L_ANKLE),
                "right_ankle": (new_target("FMC_Right_Ankle_Target"), R_ANKLE),
                "head": (new_target("FMC_Head_Target"), NOSE),
            }

            scene.frame_start = 1
            scene.frame_end = frame_count
            for frame in range(frame_count):
                scene.frame_set(frame + 1)
                for obj, landmark_index in targets.values():
                    obj.location = convert(body[frame, landmark_index])
                    obj.keyframe_insert(data_path="location", frame=frame + 1)

            def add_ik(target_bone, target_object, chain_count):
                pose_bone = armature.pose.bones[target_bone]
                constraint = pose_bone.constraints.new(type="IK")
                constraint.name = "FreeMoCap planar IK"
                constraint.target = target_object
                constraint.chain_count = chain_count
                constraint.use_rotation = True
                return constraint

            add_ik("mixamorig:LeftForeArm", targets["left_wrist"][0], 2)
            add_ik("mixamorig:RightForeArm", targets["right_wrist"][0], 2)
            add_ik("mixamorig:LeftLeg", targets["left_ankle"][0], 2)
            add_ik("mixamorig:RightLeg", targets["right_ankle"][0], 2)

            # Keep the character root near the captured pelvis motion.
            hips = armature.pose.bones["mixamorig:Hips"]
            for frame in range(frame_count):
                scene.frame_set(frame + 1)
                pelvis = convert((body[frame, L_HIP] + body[frame, R_HIP]) * 0.5)
                hips.location = armature.matrix_world.inverted() @ pelvis
                hips.keyframe_insert(data_path="location", frame=frame + 1)

            bpy.ops.object.select_all(action="DESELECT")
            armature.select_set(True)
            bpy.context.view_layer.objects.active = armature
            bpy.ops.object.mode_set(mode="POSE")
            bpy.ops.nla.bake(
                frame_start=1,
                frame_end=frame_count,
                step=1,
                only_selected=False,
                visual_keying=True,
                clear_constraints=True,
                clear_parents=False,
                use_current_action=False,
                bake_types={"POSE"},
            )
            bpy.ops.object.mode_set(mode="OBJECT")

            action = armature.animation_data.action
            action.name = f"Hulda_{recording_path.name}_Planar_FreeMoCap"
            action.use_fake_user = True

            # Attach the existing weapon helpers to the right hand for this quick pass.
            for obj_name, bone_name in {
                "R_GripRoot_Target": "mixamorig:RightHand",
                "R_GripOrient": "mixamorig:RightHand",
                "Rod_HandlePivot": "mixamorig:RightHand",
                "IK_IndexTip": "mixamorig:RightHand",
                "IK_ThumbTip": "mixamorig:RightHand",
                "R_IndexTip_Target": "mixamorig:RightHandIndex4",
                "R_ThumbTip_Target": "mixamorig:RightHandThumb4",
            }.items():
                obj = bpy.data.objects.get(obj_name)
                if obj:
                    obj.parent = armature
                    obj.parent_type = "BONE"
                    obj.parent_bone = bone_name
                    obj.hide_viewport = False
                    obj.hide_render = False

            scene.frame_set(1)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
            print({"saved": str(output_path), "frames": frame_count, "action": action.name})
            '''
        )
    )

    command = [
        "blender",
        "--background",
        "--python",
        str(script_path),
        "--",
        str(tmp_base_blend),
        str(recording_path),
        str(output_path),
    ]
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    print(completed.stdout)
    if completed.stderr:
        print(completed.stderr)
    if not output_path.exists():
        raise FileNotFoundError(f"Retarget did not create expected output: {output_path}")

    recordings_volume.commit()
    return {
        "status": "ok",
        "artifact": _hulda_artifact_path(recording_name),
        "recording_name": recording_name,
    }


def _select_smoke(gpu: str):
    gpu = gpu.lower()
    if gpu in {"none", "cpu"}:
        return smoke_cpu
    if gpu == "t4":
        return smoke_t4
    if gpu == "l4":
        return smoke_l4
    raise ValueError("Supported gpu values: none, cpu, t4, l4")


def _select_processor(gpu: str):
    gpu = gpu.lower()
    if gpu in {"none", "cpu"}:
        return process_cpu
    if gpu == "t4":
        return process_t4
    if gpu == "l4":
        return process_l4
    raise ValueError("Supported gpu values: none, cpu, t4, l4")


def _normalize_recording_path(local_recording_path: str) -> Path:
    path = Path(local_recording_path).expanduser().resolve()
    if path.name == "synchronized_videos":
        path = path.parent
    if not path.exists() or not path.is_dir():
        raise FileNotFoundError(f"Recording folder not found: {path}")
    if not (path / "synchronized_videos").exists():
        raise FileNotFoundError(f"Expected a FreeMoCap recording folder with synchronized_videos/: {path}")
    return path


def _download_volume_tree(remote_path: str, local_destination: Path) -> int:
    local_destination.mkdir(parents=True, exist_ok=True)
    remote_prefix = PurePosixPath(remote_path.strip("/"))
    count = 0

    for entry in recordings_volume.iterdir(remote_path, recursive=True):
        entry_path = PurePosixPath(str(entry.path).strip("/"))
        rel_path = entry_path.relative_to(remote_prefix)
        if str(rel_path) == ".":
            continue

        target_path = local_destination / Path(*rel_path.parts)
        entry_type = getattr(entry, "type", "")
        entry_type_name = getattr(entry_type, "name", str(entry_type)).lower()
        if "dir" in entry_type_name:
            target_path.mkdir(parents=True, exist_ok=True)
            continue

        target_path.parent.mkdir(parents=True, exist_ok=True)
        with target_path.open("wb") as file:
            for chunk in recordings_volume.read_file(f"/{entry_path}"):
                file.write(chunk)
        count += 1

    return count


def _download_volume_files(remote_paths: list[str], local_destination: Path) -> int:
    local_destination.mkdir(parents=True, exist_ok=True)
    count = 0
    for remote_path in remote_paths:
        remote = PurePosixPath(remote_path.strip("/"))
        target_path = local_destination / remote.name
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with target_path.open("wb") as file:
            for chunk in recordings_volume.read_file(f"/{remote}"):
                file.write(chunk)
        count += 1
    return count


@app.local_entrypoint()
def main(
    local_recording_path: str = "",
    remote_name: str = "",
    gpu: str = "t4",
    smoke_only: bool = False,
    skip_upload: bool = False,
    skip_process: bool = False,
    download: bool = True,
    download_artifacts_only: bool = True,
    output_dir: str = "",
    export_blender: bool = False,
    retarget_hulda: bool = False,
    base_blend_path: str = "hulda_drawing_sword_obi_mixamo.blend",
    run_blender: bool = False,
    make_jupyter_notebook: bool = False,
):
    if smoke_only:
        print(_select_smoke(gpu).remote())
        return

    if skip_upload and not remote_name:
        raise ValueError("--remote-name is required when --skip-upload is used")

    recording_path = None if skip_upload else _normalize_recording_path(local_recording_path)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    recording_name = _safe_name(remote_name) if remote_name else f"{_safe_name(recording_path.name)}_{timestamp}"
    remote_recording_path = f"/recording_sessions/{recording_name}"

    artifact_paths = _artifact_paths(recording_name)

    if not skip_upload:
        print(f"Uploading {recording_path} to Modal volume {VOLUME_NAME}:{remote_recording_path}")
        with recordings_volume.batch_upload(force=False) as upload:
            upload.put_directory(str(recording_path), remote_recording_path)

    if retarget_hulda:
        base_path = Path(base_blend_path).expanduser().resolve()
        if not base_path.exists():
            raise FileNotFoundError(f"Base Hulda blend not found: {base_path}")
        with recordings_volume.batch_upload(force=True) as upload:
            upload.put_file(str(base_path), "/assets/hulda_drawing_sword_obi_mixamo.blend")

    if skip_process:
        result = {"status": "skipped", "recording_name": recording_name}
    else:
        result = _select_processor(gpu).remote(
            recording_name=recording_name,
            run_blender=run_blender,
            make_jupyter_notebook=make_jupyter_notebook,
        )
    print(result)

    if export_blender:
        export_result = export_blender_cpu.remote(recording_name=recording_name)
        print(export_result)
        artifact_paths = export_result.get("existing_artifacts") or export_result.get("artifacts") or artifact_paths

    if retarget_hulda:
        retarget_result = retarget_hulda_cpu.remote(recording_name=recording_name)
        print(retarget_result)
        artifact_paths = [retarget_result["artifact"]]

    if download:
        destination = Path(output_dir).expanduser().resolve() if output_dir else DEFAULT_RESULTS_DIR / recording_name
        if download_artifacts_only:
            print(f"Downloading animation artifacts to {destination}")
            downloaded_files = _download_volume_files(artifact_paths, destination)
        else:
            print(f"Downloading processed recording to {destination}")
            downloaded_files = _download_volume_tree(remote_recording_path, destination)
        print(f"Downloaded {downloaded_files} file(s)")
