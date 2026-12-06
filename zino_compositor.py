import json
from pathlib import Path
from datetime import datetime


class ZinoCompositor:
    def __init__(self, manifest_path: str, output_name: str = "final_cut.mp4"):
        self.manifest_path = Path(manifest_path)
        self.output_name = output_name
        self.manifest = {}

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def build_compositing_plan(self) -> Path:
        project_dir = self.manifest_path.parent
        current_time_sec = 0.0
        sequence = []

        for shot in self.manifest.get("shots", []):
            duration = float(shot.get("duration_sec", 4.0))
            shot_id = shot["shot_id"]
            outputs = shot.get("outputs", {})

            entry = {
                "order": shot.get("index", len(sequence) + 1),
                "shot_id": shot_id,
                "title": shot.get("title", shot_id),
                "start_sec": round(current_time_sec, 2),
                "duration_sec": duration,
                "end_sec": round(current_time_sec + duration, 2),
                "visual_source": outputs.get("raw_visual", f"{shot_id}/raw_visual.mp4"),
                "audio_source": outputs.get("audio", f"{shot_id}/audio.wav"),
                "composed_shot": outputs.get("final_clip", f"{shot_id}/final_shot.mp4"),
                "status": "READY_FOR_ASSEMBLY"
            }
            sequence.append(entry)
            current_time_sec += duration

        plan = {
            "project_name": self.manifest.get("project_name", "zino_project"),
            "created_at": datetime.now().isoformat(),
            "target_master_output": self.output_name,
            "total_shots": len(sequence),
            "total_duration_sec": round(current_time_sec, 2),
            "sequence": sequence
        }

        plan_path = project_dir / "compositing_plan.json"
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)

        self.manifest["compositing_plan_file"] = "compositing_plan.json"
        self.manifest["compositing_status"] = "PLAN_READY"
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return plan_path


if __name__ == "__main__":
    print("ZinoCompositor ready. Pass a workspace/.../production_manifest.json path to run.")
  
