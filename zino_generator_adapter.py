import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path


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

    def _extract_prompt(self, shot: dict) -> str:
        return (
            shot.get("prompt")
            or shot.get("compiled_prompt")
            or shot.get("compiledPrompt")
            or shot.get("title")
            or ""
        ).strip()

    def _extract_lens(self, shot: dict) -> str:
        return (
            shot.get("lensSpec")
            or shot.get("lens_spec")
            or "35mm anamorphic cinema lens, shallow depth of field"
        ).strip()

    def _build_high_detail_prompt(self, shot: dict) -> str:
        base = self._extract_prompt(shot)
        lighting = (shot.get("lighting") or "dramatic volumetric cinematic lighting").strip()
        weather = (shot.get("weather") or "").strip()
        lens = self._extract_lens(shot)

        quality_boosters = [
            base,
            f"lighting: {lighting}",
            f"atmosphere/weather: {weather}" if weather else "",
            f"camera/optics: {lens}",
            "ultra high definition, crisp micro-textures, realistic materials, dramatic composition, film grain, masterwork cinematography",
        ]
        return ", ".join([item for item in quality_boosters if item])

    def _request_image(self, prompt: str, output_file: Path, seed: int) -> tuple[bool, str]:
        encoded_prompt = urllib.parse.quote(prompt)
        endpoints = [
            f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={self.width}&height={self.height}&seed={seed}&nologo=true&enhance=true",
            f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1280&height=720&seed={seed}&nologo=true",
        ]

        last_reason = "No response from image endpoint."
        for url in endpoints:
            for attempt in range(1, self.retries + 1):
                try:
                    req = urllib.request.Request(
                        url,
                        headers={
                            "User-Agent": "ZINO-Studio-Pipeline/2.1",
                            "Accept": "image/*",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        data = resp.read()
                        if resp.status == 200 and len(data) > 5000:
                            output_file.write_bytes(data)
                            return True, "Generated high-resolution image successfully."
                        last_reason = f"Unexpected response (status={resp.status}, bytes={len(data)})."
                except urllib.error.URLError as e:
                    last_reason = f"Network/connection error: {e.reason}"
                except TimeoutError:
                    last_reason = "Request timed out while waiting for image generation."
                except Exception as e:
                    last_reason = f"Generation error: {e}"

                if attempt < self.retries:
                    time.sleep(2 * attempt)

        return False, f"PLAN_ONLY_NO_IMAGE: {last_reason}"

    def process_shots(self) -> Path:
        if not self.manifest:
            self.load_manifest()

        project_dir = self.manifest_path.parent
        updated_shots = []

        for idx, shot in enumerate(self.manifest.get("shots", []), start=1):
            shot_id = str(shot.get("shot_id") or shot.get("id") or f"shot_{idx:02d}")
            shot_dir = project_dir / shot_id
            shot_dir.mkdir(parents=True, exist_ok=True)

            existing_outputs = shot.get("outputs") if isinstance(shot.get("outputs"), dict) else {}
            image_rel_path = existing_outputs.get("raw_visual") or f"{shot_id}/raw_visual.png"
            final_clip_rel_path = existing_outputs.get("final_clip") or f"{shot_id}/ztfdmve_clip.json"
            image_abs_path = project_dir / image_rel_path
            image_abs_path.parent.mkdir(parents=True, exist_ok=True)

            raw_prompt = self._extract_prompt(shot)
            full_prompt = self._build_high_detail_prompt(shot)

            if not raw_prompt:
                status = "SKIPPED_EMPTY_PROMPT"
                status_detail = "PLAN_ONLY_EMPTY_PROMPT: Shot has no prompt."
            else:
                seed = 1000 + idx * 17
                ok, status_detail = self._request_image(full_prompt, image_abs_path, seed=seed)
                status = (
                    "GENERATED_HIGH_RES"
                    if (ok and image_abs_path.exists() and image_abs_path.stat().st_size > 0)
                    else "PLAN_ONLY_NO_IMAGE"
                )

            job_payload = {
                "shot_id": shot_id,
                "mode": "free_high_detail_resilient",
                "target_resolution": f"{self.width}x{self.height}",
                "status": status,
                "status_detail": status_detail,
                "generated_at": datetime.now().isoformat(),
                "full_prompt": full_prompt,
                "negative_prompt": shot.get("negativeGuardrails", shot.get("negative_guardrails", "")),
                "output_visual": image_rel_path if status == "GENERATED_HIGH_RES" else None,
            }

            with open(shot_dir / "generation_job.json", "w", encoding="utf-8") as f:
                json.dump(job_payload, f, ensure_ascii=False, indent=2)

            shot_copy = dict(shot)
            shot_copy["id"] = shot_id
            shot_copy["shot_id"] = shot_id
            shot_copy["generation_status"] = status
            shot_copy["status_detail"] = status_detail
            shot_copy["outputs"] = {
                "raw_visual": image_rel_path,
                "final_clip": final_clip_rel_path,
            }
            updated_shots.append(shot_copy)

        self.manifest["shots"] = updated_shots
        self.manifest["last_generation_pass"] = datetime.now().isoformat()
        self.manifest["generator_mode"] = "free_high_detail_resilient"

        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=2)

        return self.manifest_path
        
