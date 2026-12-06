import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from zino_motion_engine import ENGINE_CODE, ENGINE_FULL_NAME, ZTFDMotionEngine


class ZinoCompositor:
    """ZINO timeline and sequence compositor backed natively by ZTFDMVE."""

    def __init__(self, manifest_path: str, fps: int = 24, width: int = 1920, height: int = 1080):
        self.manifest_path = Path(manifest_path)
        self.fps = fps
        self.width = width
        self.height = height
        self.manifest: Dict[str, Any] = {}

    def load_manifest(self) -> Dict[str, Any]:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def build_timeline_plan(self) -> Dict[str, Any]:
        if not self.manifest:
            self.load_manifest()

        project_dir = self.manifest_path.parent
        shots = self.manifest.get("shots", [])
        motion_report_path = project_dir / "ztfdmve_report.json"

        motion_by_shot: Dict[str, Dict[str, Any]] = {}
        if motion_report_path.exists():
            try:
                report_data = json.loads(motion_report_path.read_text(encoding="utf-8"))
                for item in report_data.get("shots", []):
                    sid = str(item.get("shot_id") or item.get("id") or "")
                    if sid:
                        motion_by_shot[sid] = item
            except Exception:
                pass

        timeline_items: List[Dict[str, Any]] = []
        cursor_sec = 0.0

        for idx, shot in enumerate(shots, start=1):
            shot_id = str(shot.get("shot_id") or shot.get("id") or f"shot_{idx:02d}")
            title = shot.get("title", shot_id)
            duration_sec = float(shot.get("duration_sec", shot.get("duration", 4.0)))
            outputs = shot.get("outputs") if isinstance(shot.get("outputs"), dict) else {}

            motion_info = motion_by_shot.get(shot_id, {})
            clip_path = (
                motion_info.get("clip_path")
                or outputs.get("final_clip")
                or str(project_dir / shot_id / "ztfdmve_clip.json")
            )
            raw_visual = outputs.get("raw_visual") or f"{shot_id}/raw_visual.png"

            entry = {
                "index": idx,
                "shot_id": shot_id,
                "id": shot_id,
                "title": title,
                "start_sec": round(cursor_sec, 3),
                "duration_sec": duration_sec,
                "duration": duration_sec,
                "end_sec": round(cursor_sec + duration_sec, 3),
                "raw_visual": raw_visual,
                "clip_path": clip_path,
                "motion_status": motion_info.get("status", "PENDING_ZTFDMVE"),
                "frames_count": motion_info.get("frames_count", 0),
                "checkpoints": motion_info.get("checkpoints", []),
                "transition": "cut" if idx == 1 else "crossfade_0.5s",
            }
            timeline_items.append(entry)
            cursor_sec += duration_sec

        return {
            "engine_code": ENGINE_CODE,
            "engine_full_name": ENGINE_FULL_NAME,
            "project_id": self.manifest.get("project_id", "zino_project"),
            "title": self.manifest.get("title", "ZINO Sequence"),
            "created_at": datetime.now().isoformat(),
            "resolution": {"width": self.width, "height": self.height},
            "fps": self.fps,
            "total_shots": len(timeline_items),
            "total_duration_sec": round(cursor_sec, 3),
            "render_backend": ENGINE_CODE,
            "shots": timeline_items,
        }

    def compose_sequence(self, run_motion_if_needed: bool = True) -> Dict[str, Any]:
        if not self.manifest:
            self.load_manifest()

        project_dir = self.manifest_path.parent
        motion_report_path = project_dir / "ztfdmve_report.json"

        if run_motion_if_needed and not motion_report_path.exists():
            engine = ZTFDMotionEngine(
                manifest_path=str(self.manifest_path),
                fps=self.fps,
                width=self.width,
                height=self.height,
            )
            engine.render_shots_with_checkpoints()

        plan = self.build_timeline_plan()

        plan_path = project_dir / "compositing_plan.json"
        plan_path.write_text(
            json.dumps(plan, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        master_sequence_path = project_dir / "ztfdmve_master_sequence.json"
        master_payload = {
            "engine_code": ENGINE_CODE,
            "engine_full_name": ENGINE_FULL_NAME,
            "composed_at": datetime.now().isoformat(),
            "compositing_plan_path": str(plan_path),
            "total_shots": plan["total_shots"],
            "total_duration_sec": plan["total_duration_sec"],
            "sequence": plan["shots"],
        }
        master_sequence_path.write_text(
            json.dumps(master_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        self.manifest["compositor"] = {
            "engine_code": ENGINE_CODE,
            "status": "COMPOSED_ZTFDMVE",
            "plan_path": str(plan_path),
            "master_sequence_path": str(master_sequence_path),
            "total_duration_sec": plan["total_duration_sec"],
        }
        self.manifest_path.write_text(
            json.dumps(self.manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        return {
            "status": "COMPOSED_ZTFDMVE",
            "engine_code": ENGINE_CODE,
            "plan_path": str(plan_path),
            "master_sequence_path": str(master_sequence_path),
            "final_video_path": None,
            "total_shots": plan["total_shots"],
            "total_duration_sec": plan["total_duration_sec"],
        }


def compose_from_manifest(
    manifest_path: str,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
    run_motion_if_needed: bool = True,
) -> Dict[str, Any]:
    compositor = ZinoCompositor(
        manifest_path=manifest_path,
        fps=fps,
        width=width,
        height=height,
    )
    return compositor.compose_sequence(run_motion_if_needed=run_motion_if_needed)
                
