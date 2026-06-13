import os
import subprocess
import sys
from pathlib import Path

import modal


APP_NAME = "hulda-motionbricks-smoke"
REPO_DIR = Path("/root/GR00T-WholeBodyControl")
MOTIONBRICKS_DIR = REPO_DIR / "motionbricks"

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install(
        "git",
        "git-lfs",
        "libegl1",
        "libgl1",
        "libglib2.0-0",
        "libsm6",
        "libxext6",
        "libxrender1",
    )
    .run_commands(
        f"git clone --depth 1 https://github.com/NVlabs/GR00T-WholeBodyControl.git {REPO_DIR}",
        f"cd {REPO_DIR} && git lfs install --local",
        f'cd {REPO_DIR} && git lfs pull --include="motionbricks/out/**" --exclude=""',
        f'cd {REPO_DIR} && git lfs pull --include="motionbricks/assets/skeletons/g1/meshes/**" --exclude=""',
        f"pip install -e {MOTIONBRICKS_DIR}",
    )
    .env({"MUJOCO_GL": "egl", "PYNPUT_BACKEND": "dummy"})
)


def _checkpoint_sizes() -> dict[str, int]:
    checkpoint_paths = {
        "g1_clip": MOTIONBRICKS_DIR / "out" / "G1-clip.ckpt",
        "vqvae": MOTIONBRICKS_DIR
        / "out"
        / "motionbricks_vqvae"
        / "version_1"
        / "checkpoints"
        / "model-step=2000000.ckpt",
        "pose": MOTIONBRICKS_DIR
        / "out"
        / "motionbricks_pose"
        / "version_1"
        / "checkpoints"
        / "model-step=2000000.ckpt",
        "root": MOTIONBRICKS_DIR
        / "out"
        / "motionbricks_root"
        / "version_1"
        / "checkpoints"
        / "model-step=2000000.ckpt",
    }
    return {name: path.stat().st_size for name, path in checkpoint_paths.items()}


def _run_headless_demo(max_steps: int) -> None:
    os.chdir(MOTIONBRICKS_DIR)
    subprocess.run(
        [
            sys.executable,
            "scripts/interactive_demo_g1.py",
            "--has_viewer",
            "0",
            "--controller",
            "random",
            "--max_steps",
            str(max_steps),
            "--num_runs",
            "1",
        ],
        check=True,
    )


@app.function(image=image, gpu="T4", timeout=20 * 60)
def smoke_t4(max_steps: int = 2) -> dict:
    import torch

    result = {
        "gpu": torch.cuda.get_device_name(0),
        "cuda_available": torch.cuda.is_available(),
        "cuda_device_count": torch.cuda.device_count(),
        "checkpoint_sizes": _checkpoint_sizes(),
    }
    _run_headless_demo(max_steps=max_steps)
    result["status"] = "ok"
    return result


@app.function(image=image, gpu="L4", timeout=20 * 60)
def smoke_l4(max_steps: int = 2) -> dict:
    import torch

    result = {
        "gpu": torch.cuda.get_device_name(0),
        "cuda_available": torch.cuda.is_available(),
        "cuda_device_count": torch.cuda.device_count(),
        "checkpoint_sizes": _checkpoint_sizes(),
    }
    _run_headless_demo(max_steps=max_steps)
    result["status"] = "ok"
    return result


@app.local_entrypoint()
def main(gpu: str = "t4", max_steps: int = 2):
    if gpu.lower() == "t4":
        print(smoke_t4.remote(max_steps=max_steps))
    elif gpu.lower() == "l4":
        print(smoke_l4.remote(max_steps=max_steps))
    else:
        raise ValueError("Supported values: t4, l4")
