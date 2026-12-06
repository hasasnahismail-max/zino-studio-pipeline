import json
import subprocess
from datetime import datetime
from pathlib import Path

from zino_motion_engine import ENGINE_CODE, ENGINE_FULL_NAME, ZTFDMotionEngine, resolve_ffmpeg


class ZinoCompositor:
    def __init__(
        self,
        manifest_path: str,
        output_name: str = "final_cut.mp4",
        fps: int = 24,
        width: int = 1920,
        height: int = 1080,
        max_workers: int = 2,
    ):
        self.manifest_path = Path(manifest_path)
        self.output_name = output_name
        self.fps = fps
        self.width = width
        self.height = height
        self.max_workers = max(1, max_workers)
        self.manifest: dict = {}
        self.ffmpeg_bin = resolve_ffmpeg()

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def _concat_clips(self, clip_paths: list[Path], final_path: Path) -> tuple[bool, str]:
        if not self.ffmpeg_bin:
            return False, "ffmpeg is not available in this environment; clips saved individually."
        if not clip_paths:
            return False, "No rendered shot clips available to concatenate."

        concat_list = final_path.parent / "concat_list.txt"
        lines = [f"file '{p.resolve().as_posix()}'" for p in clip_paths]
        concat_list.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(final_path.resolve()),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0 and final_path.exists():
            return True, f"Master video assembled with {ENGINE_CODE} shots."
        return False, f"Concat error: {res.stderr.strip()[-200:]}"

    def build_compositing_plan(self) -> Path:
        project_dir = self.manifest_path.parent

        # Run ZTFDMVE motion synthesis per shot with checkpointing
        motion_engine = ZTFDMotionEngine(
            manifest_path=str(self.manifest_path),
            fps=self.fps,
            width=self.width,
            height=self.height,
            max_workers=self.max_workers,
            keep_frames=False,
        )
        motion_engine.load_manifest()
        engine_report_path = motion_engine.render_shots_with_checkpoints()
        engine_report = json.loads(engine_report_path.read_text(encoding="utf-8"))
        engine_shots_map = {item["shot_id"]: item for item in engine_report.get("shots", [])}

        current_time_sec = 0.0
        sequence = []
        rendered_clips: list[Path] = []
        last_detail = ""

        for shot in self.manifest.get("shots", []):
            duration = float(shot.get("duration_sec", 4.0))
            shot_id = shot["shot_id"]
            outputs = shot.get("outputs", {})

            raw_visual_rel = outputs.get("raw_visual", f"{shot_id}/raw_visual.png")
            composed_rel = outputs.get("final_clip", f"{shot_id}/ztfdmve_shot.mp4")
            composed_abs = project_dir / composed_rel

            engine_info = engine_shots_map.get(shot_id, {})
            shot_status = engine_info.get("status", "PENDING")
            shot_detail = engine_info.get("detail", "")
            clip_ready = shot_status == "RENDERED_ZTFDMVE" and composed_abs.exists()
            last_detail = shot_detail

            if clip_ready:
                rendered_clips.append(composed_abs)

            entry = {
                "order": shot.get("index", len(sequence) + 1),
                "shot_id": shot_id,
                "title": shot.get("title", shot_id),
                "engine": ENGINE_CODE,
                "start_sec": round(current_time_sec, 2),
                "duration_sec": duration,
                "end_sec": round(current_time_sec + duration, 2),
                "visual_source": raw_visual_rel,
                "composed_shot": composed_rel,
                "clip_rendered": clip_ready,
                "compositor_detail": shot_detail,
                "status": "CLIP_READY" if clip_ready else shot_status,
            }
            sequence.append(entry)
            current_time_sec += duration

        final_cut_path = project_dir / self.output_name
        master_rendered, master_msg = self._concat_clips(rendered_clips, final_cut_path)

        plan = {
            "project_name": self.manifest.get("project_name", "zino_project"),
            "engine_full_name": ENGINE_FULL_NAME,
            "engine_code": ENGINE_CODE,
            "motion_report_file": "ztfdmve_report.json",
            "created_at": datetime.now().isoformat(),
            "ffmpeg_available": bool(self.ffmpeg_bin),
            "target_master_output": self.output_name,
            "master_video_rendered": master_rendered,
            "master_video_path": str(final_cut_path) if master_rendered else None,
            "compositor_status_detail": master_msg if rendered_clips else last_detail,
            "total_shots": len(sequence),
            "total_duration_sec": round(current_time_sec, 2),
            "sequence": sequence,
        }

        plan_path = project_dir / "compositing_plan.json"
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)

        self.manifest["compositing_plan_file"] = "compositing_plan.json"
        self.manifest["motion_engine"] = ENGINE_CODE
        self.manifest["ffmpeg_available"] = bool(self.ffmpeg_bin)
        self.manifest["compositing_status"] = "VIDEO_RENDERED" if master_rendered else "PLAN_READY"
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return plan_path


if __name__ == "__main__":
    print(f"ZinoCompositor wired to {ENGINE_CODE} ({ENGINE_FULL_NAME}).")
        
