import json
from pathlib import Path
from datetime import datetime


class ZinoGeneratorAdapter:
    def __init__(self, manifest_path: str, engine_name: str = "zino_adapter_v1"):
        self.manifest_path = Path(manifest_path)
        self.engine_name = engine_name
        self.manifest = {}

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def process_shots(self) -> Path:
        project_dir = self.manifest_path.parent
        updated_shots = []

        for shot in self.manifest.get("shots", []):
            shot_id = shot["shot_id"]
            shot_dir = project_dir / shot_id
            shot_dir.mkdir(parents=True, exist_ok=True)

            job_payload = {
                "shot_id": shot_id,
                "engine": self.engine_name,
                "status": "QUEUED_FOR_RENDER",
                "created_at": datetime.now().isoformat(),
                "duration_sec": shot.get("duration_sec", 4.0),
                "lens_spec": shot.get("lens_spec", "35mm"),
                "lighting": shot.get("lighting", "Cinematic"),
                "weather": shot.get("weather", "Clear"),
                "prompt": shot.get("compiled_prompt", ""),
                "negative_prompt": shot.get("negative_guardrails", ""),
                "target_output": shot.get("outputs", {}).get("raw_visual", f"{shot_id}/raw_visual.mp4")
            }

            with open(shot_dir / "generation_job.json", "w", encoding="utf-8") as f:
                json.dump(job_payload, f, ensure_ascii=False, indent=2)

            shot_copy = dict(shot)
            shot_copy["generation_status"] = "QUEUED_FOR_RENDER"
            shot_copy["generation_job_file"] = f"{shot_id}/generation_job.json"
            updated_shots.append(shot_copy)

        self.manifest["shots"] = updated_shots
        self.manifest["last_generation_pass"] = datetime.now().isoformat()
        self.manifest["generator_engine"] = self.engine_name

        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return self.manifest_path


if __name__ == "__main__":
    print("ZinoGeneratorAdapter ready. Pass a workspace/.../production_manifest.json path to run.")
  
