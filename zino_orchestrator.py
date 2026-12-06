import json
import re
from pathlib import Path
from typing import Any, Dict, List


class ZinoOrchestrator:
    """
    ينسّق خطة الإنتاج في zino-studio-pipeline ويحوّل مخرجات ZINO-KinoZhan-Realis
    (Master Payload, Project Snapshot, Single Scene Spec, أو صيغة المشاهد المباشرة)
    إلى خطة عمل موحّدة (production_manifest.json) متوافقة مع ZTFDMVE.
    """

    def __init__(self, workspace_root: str = "zino_workspace") -> None:
        self.workspace_root = Path(workspace_root)
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _slugify(name: str) -> str:
        cleaned = re.sub(r"[^\w\u0600-\u06FF-]+", "_", (name or "zino_project").strip())
        cleaned = re.sub(r"_+", "_", cleaned).strip("_")
        return cleaned or "zino_project"

    @staticmethod
    def _extract_format_type(payload: Dict[str, Any]) -> str:
        if isinstance(payload.get("scenes"), list):
            return "kinozhan_master_payload"
        if isinstance(payload.get("state"), dict) and isinstance(
            payload["state"].get("sequence"), list
        ):
            return "kinozhan_project_snapshot"
        if any(
            k in payload
            for k in ("compiledPrompt", "scene", "mlrp", "atmosphere", "simulation")
        ):
            return "kinozhan_scene_spec"
        return "standard_studio_spec"

    def _normalize_shots(self, payload: Dict[str, Any], fmt: str) -> List[Dict[str, Any]]:
        default_weather = (
            payload.get("weather")
            or (payload.get("atmosphere") or {}).get("weather")
            or (payload.get("atmosphere") or {}).get("summary")
            or "Clear Dry Surface"
        )
        default_lighting = (
            payload.get("lighting")
            or (payload.get("atmosphere") or {}).get("lighting")
            or "Night Cinematic Lighting"
        )
        default_lens = (
            payload.get("lensSpec")
            or ((payload.get("simulation") or {}).get("lensSpec"))
            or "35mm Cinematic Dolly"
        )
        default_guardrails = (
            payload.get("negativeGuardrails")
            or ((payload.get("simulation") or {}).get("continuitySummary"))
            or ""
        )

        raw_items: List[Any] = []
        if fmt == "kinozhan_master_payload":
            raw_items = payload.get("scenes") or []
        elif fmt == "kinozhan_project_snapshot":
            state = payload.get("state") or {}
            raw_items = state.get("sequence") or []
            controls = payload.get("controls") or {}
            if controls.get("weatherCondition"):
                default_weather = controls["weatherCondition"]
            if controls.get("lightingPhase"):
                default_lighting = controls["lightingPhase"]
            if controls.get("lensSpec"):
                default_lens = controls["lensSpec"]
            if controls.get("negativeGuardrails"):
                default_guardrails = controls["negativeGuardrails"]
        elif fmt == "kinozhan_scene_spec":
            raw_items = [payload]
        else:
            raw_items = payload.get("shots") or payload.get("timeline") or []

        normalized: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_items, start=1):
            if isinstance(item, str):
                shot_id = f"shot_{idx:02d}"
                normalized.append(
                    {
                        "id": shot_id,
                        "shot_id": shot_id,
                        "index": idx,
                        "title": f"Shot {idx:02d}",
                        "duration": 4.0,
                        "duration_sec": 4.0,
                        "lensSpec": default_lens,
                        "weather": default_weather,
                        "lighting": default_lighting,
                        "prompt": item.strip(),
                        "negativeGuardrails": default_guardrails,
                        "outputs": {
                            "raw_visual": f"{shot_id}/raw_visual.png",
                            "final_clip": f"{shot_id}/ztfdmve_clip.json",
                        },
                    }
                )
                continue

            if not isinstance(item, dict):
                continue

            scene_info = item.get("scene") if isinstance(item.get("scene"), dict) else {}
            sim_info = (
                item.get("simulation") if isinstance(item.get("simulation"), dict) else {}
            )
            atmo_info = (
                item.get("atmosphere") if isinstance(item.get("atmosphere"), dict) else {}
            )

            shot_index = int(item.get("index") or scene_info.get("index") or idx)
            shot_id = str(item.get("shot_id") or item.get("id") or f"shot_{shot_index:02d}")
            title = str(
                item.get("title")
                or scene_info.get("title")
                or scene_info.get("event")
                or f"Shot {shot_index:02d}"
            )
            duration = max(
                0.5,
                float(
                    item.get("duration")
                    or item.get("duration_sec")
                    or scene_info.get("duration")
                    or sim_info.get("duration")
                    or 4.0
                ),
            )
            lens_spec = str(
                item.get("lensSpec")
                or sim_info.get("lensSpec")
                or default_lens
            )
            weather = str(
                item.get("weather")
                or atmo_info.get("weather")
                or atmo_info.get("summary")
                or default_weather
            )
            lighting = str(
                item.get("lighting")
                or atmo_info.get("lighting")
                or default_lighting
            )
            prompt = str(
                item.get("prompt")
                or item.get("compiledPrompt")
                or scene_info.get("event")
                or title
            ).strip()
            guardrails = str(
                item.get("negativeGuardrails")
                or sim_info.get("continuitySummary")
                or default_guardrails
            )

            existing_outputs = (
                item.get("outputs") if isinstance(item.get("outputs"), dict) else {}
            )
            outputs = {
                "raw_visual": existing_outputs.get(
                    "raw_visual", f"{shot_id}/raw_visual.png"
                ),
                "final_clip": existing_outputs.get(
                    "final_clip", f"{shot_id}/ztfdmve_clip.json"
                ),
            }

            normalized.append(
                {
                    "id": shot_id,
                    "shot_id": shot_id,
                    "index": shot_index,
                    "title": title,
                    "duration": duration,
                    "duration_sec": duration,
                    "lensSpec": lens_spec,
                    "weather": weather,
                    "lighting": lighting,
                    "prompt": prompt,
                    "negativeGuardrails": guardrails,
                    "outputs": outputs,
                }
            )

        return normalized

    def build_plan(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(spec, dict):
            raise ValueError("يجب أن تكون المواصفات كائن JSON صالحاً (dict).")

        fmt = self._extract_format_type(spec)
        state = spec.get("state") if isinstance(spec.get("state"), dict) else {}
        bridge = spec.get("bridge") or state.get("bridge") or {}

        raw_project_name = (
            spec.get("project")
            or (bridge.get("gameTitle") if isinstance(bridge, dict) else None)
            or spec.get("system")
            or "zino_cinematic_project"
        )
        project_slug = self._slugify(str(raw_project_name))
        project_dir = self.workspace_root / project_slug
        shots_dir = project_dir / "shots"
        project_dir.mkdir(parents=True, exist_ok=True)
        shots_dir.mkdir(parents=True, exist_ok=True)

        shots = self._normalize_shots(spec, fmt)
        if not shots:
            raise ValueError("لم يتم العثور على أي مشاهد أو لقطات صالحة في بيانات الإدخال.")

        manifest: Dict[str, Any] = {
            "project": project_slug,
            "project_name": project_slug,
            "source_format": fmt,
            "source_system": spec.get("system") or "zino-studio-pipeline",
            "motion_engine": "ZTFDMVE",
            "project_dir": str(project_dir),
            "shots_dir": str(shots_dir),
            "weather": shots[0]["weather"],
            "lighting": shots[0]["lighting"],
            "mlrp": spec.get("mlrp"),
            "pinned_entities": spec.get("pinnedEntities") or state.get("entities") or [],
            "shots": shots,
        }

        manifest_path = project_dir / "production_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        manifest["manifest_path"] = str(manifest_path)
        return manifest
        
