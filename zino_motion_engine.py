import json
import math
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image


ENGINE_FULL_NAME = "ZINO Temporal Frame Dynamics & Multi-Layer Visual Engine"
ENGINE_CODE = "ZTFDMVE"


def resolve_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def smoothstep_ease(t: float) -> float:
    """Ease-in / ease-out curve for natural cinema camera motion."""
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _render_single_shot_worker(task: dict) -> dict:
    """Worker function to compute frames and render a shot clip under ZTFDMVE."""
    shot_id = task["shot_id"]
    title = task["title"]
    image_path = Path(task["image_path"])
    clip_path = Path(task["clip_path"])
    frames_dir = Path(task["frames_dir"])
    duration_sec = float(task["duration_sec"])
    fps = int(task["fps"])
    width = int(task["width"])
    height = int(task["height"])
    zoom_delta = float(task["zoom_delta"])
    pan_x_ratio = float(task["pan_x_ratio"])
    pan_y_ratio = float(task["pan_y_ratio"])
    ffmpeg_bin = task.get("ffmpeg_bin")
    keep_frames = bool(task.get("keep_frames", False))

    if not image_path.exists() or image_path.stat().st_size == 0:
        return {
            "shot_id": shot_id,
            "title": title,
            "engine": ENGINE_CODE,
            "status": "SKIPPED_NO_VISUAL",
            "detail": f"Source image missing: {image_path}",
            "clip_path": None,
        }

    total_frames = max(int(round(duration_sec * fps)), 1)
    frames_dir.mkdir(parents=True, exist_ok=True)
    clip_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(image_path) as img:
        base_rgba = img.convert("RGB")
        # Upscale slightly with high-quality Lanczos to preserve crispness during zoom/pan
        pad_scale = 1.0 + max(abs(zoom_delta), 0.15) + 0.10
        canvas_w = max(width, int(math.ceil(width * pad_scale)))
        canvas_h = max(height, int(math.ceil(height * pad_scale)))
        high_res_canvas = np.asarray(
            base_rgba.resize((canvas_w, canvas_h), Image.Resampling.LANCZOS),
            dtype=np.float32,
        )

    frame_paths = []
    for f_idx in range(total_frames):
        progress = 0.0 if total_frames == 1 else f_idx / (total_frames - 1)
        eased = smoothstep_ease(progress)

        current_zoom = 1.0 + (zoom_delta * eased)
        crop_w = max(64, min(canvas_w, int(round(width / current_zoom))))
        crop_h = max(64, min(canvas_h, int(round(height / current_zoom))))

        max_x = max(0, canvas_w - crop_w)
        max_y = max(0, canvas_h - crop_h)

        # Center crop shifted smoothly by pan ratios and eased motion
        center_x = max_x * 0.5
        center_y = max_y * 0.5
        offset_x = (eased - 0.5) * 2.0 * (pan_x_ratio * max_x * 0.5)
        offset_y = (eased - 0.5) * 2.0 * (pan_y_ratio * max_y * 0.5)

        x0 = int(max(0, min(max_x, round(center_x + offset_x))))
        y0 = int(max(0, min(max_y, round(center_y + offset_y))))

        cropped = high_res_canvas[y0 : y0 + crop_h, x0 : x0 + crop_w]
        frame_img = Image.fromarray(np.clip(cropped, 0, 255).astype(np.uint8), mode="RGB")
        if frame_img.size != (width, height):
            frame_img = frame_img.resize((width, height), Image.Resampling.LANCZOS)

        frame_file = frames_dir / f"frame_{f_idx:05d}.png"
        frame_img.save(frame_file, format="PNG", compress_level=1)
        frame_paths.append(frame_file)

    if ffmpeg_bin:
        pattern = str((frames_dir / "frame_%05d.png").resolve())
        cmd = [
            ffmpeg_bin,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            pattern,
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(clip_path.resolve()),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if not keep_frames:
            for fp in frame_paths:
                fp.unlink(missing_ok=True)
            try:
                frames_dir.rmdir()
            except OSError:
                pass

        if proc.returncode == 0 and clip_path.exists():
            return {
                "shot_id": shot_id,
                "title": title,
                "engine": ENGINE_CODE,
                "status": "RENDERED_ZTFDMVE",
                "detail": f"Rendered {total_frames} frames with {ENGINE_CODE} smooth motion.",
                "clip_path": str(clip_path),
                "frames_count": total_frames,
            }
        return {
            "shot_id": shot_id,
            "title": title,
            "engine": ENGINE_CODE,
            "status": "FRAMES_READY_NO_ENCODE",
            "detail": f"Frames computed, video encode issue: {proc.stderr.strip()[-200:]}",
            "clip_path": None,
            "frames_count": total_frames,
        }

    return {
        "shot_id": shot_id,
        "title": title,
        "engine": ENGINE_CODE,
        "status": "FRAMES_READY_NO_FFMPEG",
        "detail": f"Computed {total_frames} high-precision frames in {frames_dir}; ffmpeg unavailable for MP4 encoding.",
        "clip_path": None,
        "frames_count": total_frames,
    }


class ZTFDMotionEngine:
    """ZINO Temporal Frame Dynamics & Multi-Layer Visual Engine (ZTFDMVE)."""

    def __init__(
        self,
        manifest_path: str,
        fps: int = 24,
        width: int = 1920,
        height: int = 1080,
        max_workers: int = 2,
        keep_frames: bool = False,
    ):
        self.manifest_path = Path(manifest_path)
        self.fps = fps
        self.width = width
        self.height = height
        self.max_workers = max(1, max_workers)
        self.keep_frames = keep_frames
        self.manifest: dict = {}
        self.ffmpeg_bin = resolve_ffmpeg()

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def _build_tasks(self, project_dir: Path) -> list[dict]:
        tasks = []
        for idx, shot in enumerate(self.manifest.get("shots", []), start=1):
            shot_id = shot["shot_id"]
            shot_dir = project_dir / shot_id
            outputs = shot.get("outputs", {})
            raw_visual_rel = outputs.get("raw_visual", f"{shot_id}/raw_visual.png")
            clip_rel = outputs.get("final_clip", f"{shot_id}/ztfdmve_shot.mp4")

            # Alternate subtle cinema zoom & pan directions across shots
            direction = 1.0 if idx % 2 == 1 else -1.0
            zoom_delta = 0.12 * direction
            pan_x_ratio = 0.25 * direction
            pan_y_ratio = 0.10 * (-direction)

            tasks.append(
                {
                    "shot_id": shot_id,
                    "title": shot.get("title", shot_id),
                    "image_path": str(project_dir / raw_visual_rel),
                    "clip_path": str(project_dir / clip_rel),
                    "frames_dir": str(shot_dir / "ztfdmve_frames"),
                    "duration_sec": float(shot.get("duration_sec", 4.0)),
                    "fps": self.fps,
                    "width": self.width,
                    "height": self.height,
                    "zoom_delta": zoom_delta,
                    "pan_x_ratio": pan_x_ratio,
                    "pan_y_ratio": pan_y_ratio,
                    "ffmpeg_bin": self.ffmpeg_bin,
                    "keep_frames": self.keep_frames,
                }
            )
        return tasks

    def render_shots_with_checkpoints(self) -> Path:
        project_dir = self.manifest_path.parent
        report_path = project_dir / "ztfdmve_report.json"

        # Load existing checkpoints if resuming an interrupted run
        existing_results: dict[str, dict] = {}
        if report_path.exists():
            try:
                prev = json.loads(report_path.read_text(encoding="utf-8"))
                for item in prev.get("shots", []):
                    if item.get("status") == "RENDERED_ZTFDMVE" and item.get("clip_path"):
                        if Path(item["clip_path"]).exists():
                            existing_results[item["shot_id"]] = item
            except Exception:
                pass

        tasks = self._build_tasks(project_dir)
        pending_tasks = [t for t in tasks if t["shot_id"] not in existing_results]
        results_by_id = dict(existing_results)

        if pending_tasks:
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                future_map = {executor.submit(_render_single_shot_worker, t): t["shot_id"] for t in pending_tasks}
                for future in as_completed(future_map):
                    shot_res = future.result()
                    results_by_id[shot_res["shot_id"]] = shot_res

                    # Save checkpoint immediately after each shot completes
                    ordered_so_far = [results_by_id[t["shot_id"]] for t in tasks if t["shot_id"] in results_by_id]
                    checkpoint_payload = {
                        "engine_full_name": ENGINE_FULL_NAME,
                        "engine_code": ENGINE_CODE,
                        "updated_at": datetime.now().isoformat(),
                        "resolution": f"{self.width}x{self.height}",
                        "fps": self.fps,
                        "ffmpeg_available": bool(self.ffmpeg_bin),
                        "shots": ordered_so_far,
                    }
                    report_path.write_text(json.dumps(checkpoint_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        ordered_results = [results_by_id[t["shot_id"]] for t in tasks if t["shot_id"] in results_by_id]
        final_payload = {
            "engine_full_name": ENGINE_FULL_NAME,
            "engine_code": ENGINE_CODE,
            "completed_at": datetime.now().isoformat(),
            "resolution": f"{self.width}x{self.height}",
            "fps": self.fps,
            "ffmpeg_available": bool(self.ffmpeg_bin),
            "total_shots": len(ordered_results),
            "rendered_shots": sum(1 for r in ordered_results if r.get("status") == "RENDERED_ZTFDMVE"),
            "shots": ordered_results,
        }
        report_path.write_text(json.dumps(final_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return report_path
  
