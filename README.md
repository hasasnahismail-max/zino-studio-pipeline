# ZINO Studio Pipeline

Modular production pipeline for cinematic AI workflows, decoupled from spec compilation.

## Architecture
- **Spec Compiler:** `ZINO-KinoZhan-Realis` (external JSON spec input)
- **Scene Orchestrator (`zino_orchestrator.py`):** Parses scene specs, normalizes shots, and builds workspace manifests
- **Generation Adapter (`zino_generator_adapter.py`):** Prepares per-shot render jobs and updates manifest state
- **Compositor (`zino_compositor.py`):** Builds timeline sequencing and compositing plans
- **Pipeline Runner (`run_pipeline.py`):** Executes orchestration, generation job prep, and compositing planning in sequence
- 
