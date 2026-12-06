import json
from pathlib import Path

from zino_orchestrator import ZinoSceneOrchestrator
from zino_generator_adapter import ZinoGeneratorAdapter
from zino_compositor import ZinoCompositor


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

    # 1. Orchestration
    orchestrator = ZinoSceneOrchestrator(str(spec_file))
    orchestrator.load_spec()
    project_dir = orchestrator.build_workspace(project_name=project_name)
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

    print("Pipeline completed.")
    print("Workspace:", project_dir.resolve())
    print("Manifest:", manifest_path.resolve())
    print("Compositing Plan:", plan_path.resolve())


if __name__ == "__main__":
    main()
    
