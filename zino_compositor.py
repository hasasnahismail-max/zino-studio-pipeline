import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime


class ZinoCompositor:
    def __init__(
        self,
        manifest_path: str,
        output_name: str = "final_cut.mp4",
        fps: int = 24,
        width: int = 1920,
        height: int = 1080,
    ):
        self.manifest_path = Path(manifest_path)
        self.output_name = output_name
        self.fps = fps
        self.width = width
        self.height = height
        self.manifest = {}

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def _render_shot_clip(self, image_path: Path, clip_path: Path, duration_sec: float) -> bool:
        if shutil.which("ffmpeg") is None or not image_path.exists():
            return False

        total_frames = max(int(duration_sec * self.fps), self.fps)
        filter_expr = (
            f"zoompan=z='min(zoom+0.0008,1.12)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:s={self.width}x{self.height}:fps={self.fps},"
            f"format=yuv420p"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(image_path),
            "-vf",
            filter_expr,
            "-t",
            str(duration_sec),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(clip_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return res.returncode == 0 and clip_path.exists()

    def _concat_clips(self, clip_paths: list, final_path: Path) -> bool:
        if shutil.which("ffmpeg") is None or not clip_paths:
            return False

        concat_list = final_path.parent / "concat_list.txt"
        lines = [f"file '{p.resolve().as_posix()}'" for p in clip_paths]
        concat_list.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(final_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return res.returncode == 0 and final_path.exists()

    def build_compositing_plan(self) -> Path:
        project_dir = self.manifest_path.parent
        current_time_sec = 0.0
        sequence = []
        rendered_clips = []

        for shot in self.manifest.get("shots", []):
            duration = float(shot.get("duration_sec", 4.0))
            shot_id = shot["shot_id"]
            shot_dir = project_dir / shot_id
            outputs = shot.get("outputs", {})

            raw_visual_rel = outputs.get("raw_visual", f"{shot_id}/raw_visual.png")
            raw_visual_abs = project_dir / raw_visual_rel
            composed_rel = outputs.get("final_clip", f"{shot_id}/final_shot.mp4")
            composed_abs = project_dir / composed_rel

            clip_ready = self._render_shot_clip(raw_visual_abs, composed_abs, duration)
            if clip_ready:
                rendered_clips.append(composed_abs)

            entry = {
                "order": shot.get("index", len(sequence) + 1),
                "shot_id": shot_id,
                "title": shot.get("title", shot_id),
                "start_sec": round(current_time_sec, 2),
                "duration_sec": duration,
                "end_sec": round(current_time_sec + duration, 2),
                "visual_source": raw_visual_rel,
                "composed_shot": composed_rel,
                "clip_rendered": clip_ready,
                "status": "CLIP_READY" if clip_ready else "PLAN_ONLY_NO_FFMPEG",
            }
            sequence.append(entry)
            current_time_sec += duration

        final_cut_path = project_dir / self.output_name
        master_rendered = self._concat_clips(rendered_clips, final_cut_path)

        plan = {
            "project_name": self.manifest.get("project_name", "zino_project"),
            "created_at": datetime.now().isoformat(),
            "target_master_output": self.output_name,
            "master_video_rendered": master_rendered,
            "master_video_path": str(final_cut_path) if master_rendered else None,
            "total_shots": len(sequence),
            "total_duration_sec": round(current_time_sec, 2),
            "sequence": sequence,
        }

        plan_path = project_dir / "compositing_plan.json"
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)

        self.manifest["compositing_plan_file"] = "compositing_plan.json"
        self.manifest["compositing_status"] = "VIDEO_RENDERED" if master_rendered else "PLAN_READY"
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return plan_path


if __name__ == "__main__":
    print("ZinoCompositor ready. Pass a workspace/.../production_manifest.json path to run.")
    
