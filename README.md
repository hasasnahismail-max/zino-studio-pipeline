# ZINO Studio Pipeline

Modular production pipeline for cinematic AI workflows, decoupled from spec compilation.

## Architecture
- **Spec Compiler:** `ZINO-KinoZhan-Realis` (external JSON spec input)
- **Scene Orchestrator (`zino_orchestrator.py`):** Parses scene specs, normalizes shots, and builds workspace manifests
- **Generation Adapter (`zino_generator_adapter.py`):** Builds high-detail cinematic prompts, generates high-resolution visuals with retries, and updates manifest state
- **Compositor (`zino_compositor.py`):** Builds timeline sequencing, applies subtle camera motion, renders clips, and outputs `final_cut.mp4`
- **Pipeline Runner (`run_pipeline.py`):** Executes orchestration, high-detail generation, and compositing in sequence
- 
