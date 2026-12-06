import base64
import json
import os
import time
from pathlib import Path
from typing import Any, Dict
import requests


def _get_secret(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return ""


class ZinoVideoEngine:
    """Real video generator module for ZINO Studio Pipeline."""

    def __init__(self, manifest_path: str, fps: int = 24, width: int = 1280, height: int = 720):
        self.manifest_path = Path(manifest_path)
        self.fps = fps
        self.width = width
        self.height = height
        self.manifest: Dict[str, Any] = {}
        self.fal_key = _get_secret("FAL_KEY")

    def load_manifest(self) -> Dict[str, Any]:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found: {self.manifest_path}")
        with open(self.manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)
        return self.manifest

    def _image_to_data_uri(self, img_path: Path) -> str:
        b64 = base64.b64encode(img_path.read_bytes()).decode("utf-8")
        return f"data:image/png;base64,{b64}"

    def _generate_via_fal_image_to_video(self, image_data_uri: str, prompt: str, out_mp4: Path) -> bool:
        if not self.fal_key:
            return False

        headers = {
            "Authorization": f"Key {self.fal_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": prompt,
            "image_url": image_data_uri,
        }
        endpoint = "https://queue.fal.run/fal-ai/wan/v2.1/a14b/image-to-video"
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=120)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"fal.ai error {resp.status_code}: {resp.text[:300]}")

        data = resp.json()
        if "request_id" in data and "video" not in data:
            status_url = data.get("status_url") or data.get("response_url")
            for _ in range(40):
                time.sleep(3)
                st_resp = requests.get(
                    data.get("response_url") or status_url,
                    headers={"Authorization": f"Key {self.fal_key}"},
                    timeout=60,
                )
                if st_resp.status_code == 200:
                    st_json = st_resp.json()
                    video_info = st_json.get("video") or st_json.get("data", {}).get("video")
                    if video_info and video_info.get("url"):
                        vid_bytes = requests.get(video_info["url"], timeout=120).content
                        out_mp4.write_bytes(vid_bytes)
                        return out_mp4.exists() and out_mp4.stat().st_size > 0
        else:
            video_info = data.get("video")
            if video_info and video_info.get("url"):
                vid_bytes = requests.get(video_info["url"], timeout=120).content
                out_mp4.write_bytes(vid_bytes)
                return out_mp4.exists() and out_mp4.stat().st_size > 0

        return False

    def process_videos(self) -> Dict[str, Any]:
        if not self.manifest:
            self.load_manifest()

        project_dir = self.manifest_path.parent
        shots = self.manifest.get("shots", [])
        generated_videos = []

        for idx, shot in enumerate(shots, start=1):
            shot_id = str(shot.get("shot_id") or shot.get("id") or f"shot_{idx:02d}")
            prompt = (
                shot.get("compiledPrompt")
                or shot.get("prompt")
                or shot.get("title")
                or "Cinematic realistic motion shot"
            )
            outputs = shot.setdefault("outputs", {})
            raw_rel = outputs.get("raw_visual", "")
            img_path = project_dir / raw_rel if raw_rel else None

            shot_dir = project_dir / shot_id
            shot_dir.mkdir(parents=True, exist_ok=True)
            out_mp4 = shot_dir / "scene_motion.mp4"

            if not img_path or not img_path.exists() or img_path.stat().st_size == 0:
                shot["video_status"] = "SKIPPED_NO_SOURCE_IMAGE"
                shot["video_detail"] = "لا توجد صورة مصدرية لهذه اللقطة لتوليد الفيديو منها."
                continue

            if not self.fal_key:
                shot["video_status"] = "MISSING_API_KEY"
                shot["video_detail"] = "أضف FAL_KEY في Streamlit Secrets لتفعيل توليد الفيديو الحقيقي."
                continue

            try:
                data_uri = self._image_to_data_uri(img_path)
                ok = self._generate_via_fal_image_to_video(data_uri, prompt, out_mp4)
                if ok:
                    rel_mp4 = str(out_mp4.relative_to(project_dir))
                    outputs["video_clip"] = rel_mp4
                    shot["video_status"] = "GENERATED_MP4"
                    shot["video_detail"] = "تم توليد فيديو اللقطة بنجاح."
                    generated_videos.append({"shot_id": shot_id, "path": str(out_mp4)})
                else:
                    shot["video_status"] = "FAILED_VIDEO_GEN"
                    shot["video_detail"] = "لم يقم المزوّد بإرجاع ملف فيديو صالح."
            except Exception as e:
                shot["video_status"] = "ERROR_VIDEO_GEN"
                shot["video_detail"] = str(e)

        self.manifest["video_engine"] = {
            "status": "COMPLETED" if generated_videos else "NO_VIDEO_GENERATED",
            "generated_count": len(generated_videos),
            "videos": generated_videos,
            "primary_video": generated_videos[0]["path"] if generated_videos else None,
        }
        self.manifest_path.write_text(
            json.dumps(self.manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.manifest["video_engine"]
      
