import json
from pathlib import Path

from zino_compositor import ZinoCompositor
from zino_generator_adapter import ZinoGeneratorAdapter
from zino_orchestrator import ZinoOrchestrator
from zino_video_engine import ZinoVideoEngine


def run_from_spec_data(
    spec_data: dict,
    project_name: str = "zino_film",
    width: int = 1920,
    height: int = 1080,
    spec_save_path: str = "input/scene_spec.json",
) -> dict:
    spec_file = Path(spec_save_path)
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    with open(spec_file, "w", encoding="utf-8") as f:
        json.dump(spec_data, f, ensure_ascii=False, indent=2)

    payload = dict(spec_data)
    if not payload.get("project") and project_name:
        payload["project"] = project_name

    # 1. Orchestration (يحوّل masterPayload / snapshot / spec إلى production_manifest.json)
    orchestrator = ZinoOrchestrator()
    manifest = orchestrator.build_plan(payload)
    manifest_path = Path(manifest["manifest_path"])
    project_dir = Path(manifest["project_dir"])

    # 2. High-Detail Visual Generation
    generator = ZinoGeneratorAdapter(
        str(manifest_path),
        width=width,
        height=height,
        retries=3,
    )
    generator.load_manifest()
    generator.process_shots()

    # 2.5 Real Video Generation (.mp4)
    video_engine = ZinoVideoEngine(
        str(manifest_path),
        fps=24,
        width=width,
        height=height,
    )
    video_engine.load_manifest()
    video_engine.process_videos()

    # 3. ZTFDMVE Motion & Compositing
    compositor = ZinoCompositor(
        str(manifest_path),
        fps=24,
        width=width,
        height=height,
    )
    compositor.load_manifest()
    compose_result = compositor.compose_sequence(run_motion_if_needed=True)
    plan_path = Path(compose_result["plan_path"])

    return {
        "workspace": str(project_dir.resolve()),
        "manifest": str(manifest_path.resolve()),
        "compositing_plan": str(plan_path.resolve()),
    }


def main(
    spec_path: str = "input/scene_spec.json",
    project_name: str = "zino_film",
    width: int = 1920,
    height: int = 1080,
) -> None:
    spec_file = Path(spec_path)
    if not spec_file.exists():
        sample = {
            "project": project_name,
            "weather": "Night Rain",
            "lighting": "High Contrast Volumetric Cinematic",
            "timeline": [
                {
                    "title": "Scene 1 - Establishing Shot",
                    "duration": 4.0,
                    "lensSpec": "35mm anamorphic cinema lens",
                    "compiledPrompt": "Wide cinematic shot of a rain-slicked city street",
                    "negativeGuardrails": "blurry, watermark, distorted",
                }
            ],
        }
        spec_file.parent.mkdir(parents=True, exist_ok=True)
        with open(spec_file, "w", encoding="utf-8") as f:
            json.dump(sample, f, ensure_ascii=False, indent=2)

    with open(spec_file, "r", encoding="utf-8") as f:
        spec_data = json.load(f)

    result = run_from_spec_data(
        spec_data=spec_data,
        project_name=project_name,
        width=width,
        height=height,
        spec_save_path=str(spec_file),
    )

    print("Pipeline completed.")
    print("Workspace:", result["workspace"])
    print("Manifest:", result["manifest"])
    print("Compositing Plan:", result["compositing_plan"])


if __name__ == "__main__":
    main()
    
