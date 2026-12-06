import json
from pathlib import Path
from datetime import datetime


class ZinoSceneOrchestrator:
    def __init__(self, spec_path: str, workspace_root: str = "workspace"):
        self.spec_path = Path(spec_path)
        self.workspace_root = Path(workspace_root)
        self.spec_data = {}
        self.manifest = {}

    def load_spec(self) -> dict:
        if not self.spec_path.exists():
            raise FileNotFoundError(f"Spec file not found: {self.spec_path}")
        with open(self.spec_path, "r", encoding="utf-8") as f:
            self.spec_data = json.load(f)
        return self.spec_data

    def normalize_shots(self) -> list:
        if isinstance(self.spec_data.get("timeline"), list):
            raw_shots = self.spec_data["timeline"]
        elif isinstance(self.spec_data.get("shots"), list):
            raw_shots = self.spec_data["shots"]
        else:
            raw_shots = [self.spec_data]

        shots = []
        for idx, item in enumerate(raw_shots, start=1):
            shot_id = f"shot_{idx:03d}"
            prompt = (
                item.get("compiledPrompt")
                or item.get("prompt")
                or item.get("masterPrompt")
                or ""
            ).strip()

            negative = (
                item.get("negativeGuardrails")
                or item.get("negativePrompt")
                or ""
            ).strip()

            shots.append({
                "shot_id": shot_id,
                "index": idx,
                "title": item.get("title", f"Shot {idx}"),
                "duration_sec": float(item.get("duration", 4.0)),
                "mlrp": item.get("mlrp", self.spec_data.get("mlrp", "N/A")),
                "weather": item.get("weather", self.spec_data.get("weather", "Clear")),
                "lighting": item.get("lighting", self.spec_data.get("lighting", "Cinematic")),
                "lens_spec": item.get("lensSpec", self.spec_data.get("lensSpec", "35mm")),
                "compiled_prompt": prompt,
                "negative_guardrails": negative,
                "status": "READY" if prompt else "MISSING_PROMPT",
                "outputs": {
                    "raw_visual": f"{shot_id}/raw_visual.mp4",
                    "audio": f"{shot_id}/audio.wav",
                    "final_clip": f"{shot_id}/final_shot.mp4"
                }
            })
        return shots

    def build_workspace(self, project_name: str = "zino_film") -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        project_dir = self.workspace_root / f"{project_name}_{stamp}"
        project_dir.mkdir(parents=True, exist_ok=True)

        shots = self.normalize_shots()
        for shot in shots:
            shot_dir = project_dir / shot["shot_id"]
            shot_dir.mkdir(parents=True, exist_ok=True)

            with open(shot_dir / "shot_spec.json", "w", encoding="utf-8") as f:
                json.dump(shot, f, ensure_ascii=False, indent=2)

            with open(shot_dir / "prompt.txt", "w", encoding="utf-8") as f:
                f.write(shot["compiled_prompt"] + "\n")
                if shot["negative_guardrails"]:
                    f.write("\n[NEGATIVE]\n" + shot["negative_guardrails"] + "\n")

        self.manifest = {
            "project_name": project_name,
            "created_at": datetime.now().isoformat(),
            "source_spec": str(self.spec_path),
            "total_shots": len(shots),
            "total_duration_sec": sum(s["duration_sec"] for s in shots),
            "shots": shots
        }

        with open(project_dir / "production_manifest.json", "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return project_dir

    def print_report(self):
        print(f"Project: {self.manifest.get('project_name')}")
        print(f"Shots: {self.manifest.get('total_shots')} | Duration: {self.manifest.get('total_duration_sec')}s")
        print("-" * 50)
        for s in self.manifest.get("shots", []):
            print(f"{s['shot_id']} | {s['title']} | {s['duration_sec']}s | {s['status']}")


if __name__ == "__main__":
    spec_file = Path("input/scene_spec.json")
    if not spec_file.exists():
        sample = {
            "project": "ZINO_Test_Sequence",
            "weather": "Night Rain",
            "lighting": "High Contrast Cinematic",
            "timeline": [
                {
                    "title": "Opening Night Street",
                    "duration": 4.0,
                    "lensSpec": "35mm",
                    "compiledPrompt": "Night street after rain, wet asphalt reflections, moody cinematic lighting, steady camera.",
                    "negativeGuardrails": "blurry, distorted, low quality"
                }
            ]
        }
        spec_file.parent.mkdir(parents=True, exist_ok=True)
        with open(spec_file, "w", encoding="utf-8") as f:
            json.dump(sample, f, ensure_ascii=False, indent=2)

    orch = ZinoSceneOrchestrator(str(spec_file))
    orch.load_spec()
    out_dir = orch.build_workspace()
    orch.print_report()
    print("Saved to:", out_dir.resolve())
          
