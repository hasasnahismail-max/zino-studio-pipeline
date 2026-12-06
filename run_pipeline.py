import json
from pathlib import Path

from zino_orchestrator import ZinoSceneOrchestrator
from zino_generator_adapter import ZinoGeneratorAdapter
from zino_compositor import ZinoCompositor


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

    resolved_project = spec_data.get("project") or project_name

    # 1. Orchestration
    orchestrator = ZinoSceneOrchestrator(str(spec_file))
    orchestrator.load_spec()
    project_dir = orchestrator.build_workspace(project_name=resolved_project)
    manifest_path = project_dir / "production_manifest.json"

    # 2. High-Detail Generation
    generator = ZinoGeneratorAdapter(
        str(manifest_path),
        width=width,
        height=height,
        retries=3,
    )
    generator.load_manifest()
    generator.process_shots()

    # 3. Compositing & Final Cut
    compositor = ZinoCompositor(
        str(manifest_path),
        output_name="final_cut.mp4",
        fps=24,
        width=width,
        height=height,
    )
    compositor.load_manifest()
    plan_path = compositor.build_compositing_plan()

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
):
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
                    "compiledPrompt": "Wide cinematic shot of a rain-slicked city street at night, glowing reflections on wet asphalt, atmospheric depth.",
                    "negativeGuardrails": "blurry, watermark, distorted, low resolution",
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
    
