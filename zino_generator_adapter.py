import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from datetime import datetime


class ZinoGeneratorAdapter:
    def __init__(
        self,
        manifest_path: str,
        width: int = 1920,
        height: int = 1080,
        retries: int = 3,
    ):
        self.manifest_path = Path(manifest_path)
        self.width = width
        self.height = height
        self.retries = retries
        self.manifest = {}

    def load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def _build_high_detail_prompt(self, shot: dict) -> str:
        base = (shot.get("compiled_prompt") or "").strip()
        lighting = (shot.get("lighting") or "dramatic volumetric cinematic lighting").strip()
        weather = (shot.get("weather") or "").strip()
        lens = (shot.get("lens_spec") or "35mm anamorphic cinema lens, shallow depth of field").strip()

        quality_boosters = [
            base,
            f"lighting: {lighting}",
            f"atmosphere/weather: {weather}" if weather else "",
            f"camera/optics: {lens}",
            "ultra high definition, crisp micro-textures, realistic materials, dramatic composition, film grain, masterwork cinematography",
        ]
        return ", ".join([item for item in quality_boosters if item])

    def _request_image(self, prompt: str, output_file: Path, seed: int) -> bool:
        encoded_prompt = urllib.parse.quote(prompt)
        endpoints = [
            f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={self.width}&height={self.height}&seed={seed}&nologo=true&enhance=true",
            f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1280&height=720&seed={seed}&nologo=true",
        ]

        for url in endpoints:
            for attempt in range(1, self.retries + 1):
                try:
                    req = urllib.request.Request(
                        url,
                        headers={
                            "User-Agent": "ZINO-Studio-Pipeline/2.0",
                            "Accept": "image/*",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        data = resp.read()
                        if resp.status == 200 and len(data) > 5000:
                            output_file.write_bytes(data)
                            return True
                except Exception:
                    if attempt < self.retries:
                        time.sleep(2 * attempt)
        return False

    def process_shots(self) -> Path:
        project_dir = self.manifest_path.parent
        updated_shots = []

        for idx, shot in enumerate(self.manifest.get("shots", []), start=1):
            shot_id = shot["shot_id"]
            shot_dir = project_dir / shot_id
            shot_dir.mkdir(parents=True, exist_ok=True)

            full_prompt = self._build_high_detail_prompt(shot)
            image_rel_path = f"{shot_id}/raw_visual.png"
            image_abs_path = project_dir / image_rel_path

            status = "FAILED"
            error_msg = ""

            if not (shot.get("compiled_prompt") or "").strip():
                status = "SKIPPED_EMPTY_PROMPT"
            else:
                seed = 1000 + idx * 17
                ok = self._request_image(full_prompt, image_abs_path, seed=seed)
                if ok and image_abs_path.exists():
                    status = "GENERATED_HIGH_RES"
                else:
                    status = "FAILED"
                    error_msg = "All free high-detail endpoints/retries exhausted for this shot."

            job_payload = {
                "shot_id": shot_id,
                "mode": "free_high_detail_resilient",
                "target_resolution": f"{self.width}x{self.height}",
                "status": status,
                "generated_at": datetime.now().isoformat(),
                "full_prompt": full_prompt,
                "negative_prompt": shot.get("negative_guardrails", ""),
                "output_visual": image_rel_path if status == "GENERATED_HIGH_RES" else None,
                "error": error_msg,
            }

            with open(shot_dir / "generation_job.json", "w", encoding="utf-8") as f:
                json.dump(job_payload, f, ensure_ascii=False, indent=2)

            shot_copy = dict(shot)
            shot_copy["generation_status"] = status
            shot_copy["outputs"]["raw_visual"] = image_rel_path
            updated_shots.append(shot_copy)

        self.manifest["shots"] = updated_shots
        self.manifest["last_generation_pass"] = datetime.now().isoformat()
        self.manifest["generator_mode"] = "free_high_detail_resilient"

        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return self.manifest_path
        
