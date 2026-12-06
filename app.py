import json
from pathlib import Path
import streamlit as st

from run_pipeline import run_from_spec_data
from zino_motion_engine import ENGINE_CODE, ENGINE_FULL_NAME


st.set_page_config(
    page_title="ZINO Studio Pipeline — ZTFDMVE",
    page_icon="🎬",
    layout="wide",
)

st.title("🎬 ZINO Studio Pipeline")
st.caption(f"Powered by {ENGINE_FULL_NAME} ({ENGINE_CODE}) — Modular cinematic production studio.")

DEFAULT_SPEC = {
    "project": "zino_cinematic_demo",
    "weather": "Night Rain",
    "lighting": "High Contrast Volumetric Cinematic",
    "timeline": [
        {
            "title": "Shot 1 - Rain-Slicked Alley",
            "duration": 4.0,
            "lensSpec": "35mm anamorphic cinema lens",
            "compiledPrompt": "Wide cinematic shot of a rain-slicked city street at night, neon reflections on wet asphalt, atmospheric mist.",
            "negativeGuardrails": "blurry, watermark, distorted, low resolution",
        },
        {
            "title": "Shot 2 - Close-Up Optics",
            "duration": 3.5,
            "lensSpec": "50mm prime cinema lens",
            "compiledPrompt": "Dramatic close-up of a weathered metallic camera lens catching warm streetlamp highlights in rain.",
            "negativeGuardrails": "blurry, watermark, distorted, extra artifacts",
        },
    ],
}

with st.sidebar:
    st.header("إعدادات الإنتاج")
    st.info(f"**المحرك:** `{ENGINE_CODE}`\n\n{ENGINE_FULL_NAME}")
    project_name = st.text_input("اسم المشروع", value="zino_cinematic_demo")
    resolution_choice = st.selectbox(
        "دقة التوليد والإخراج",
        options=["1920x1080 (Full HD)", "1280x720 (HD)"],
        index=0,
    )
    width, height = (1920, 1080) if resolution_choice.startswith("1920") else (1280, 720)

st.subheader("1. إدخال مواصفات المشاهد (JSON)")
uploaded_file = st.file_uploader("ارفع ملف JSON (اختياري)", type=["json"])

initial_json_text = json.dumps(DEFAULT_SPEC, ensure_ascii=False, indent=2)
if uploaded_file is not None:
    try:
        initial_json_text = uploaded_file.getvalue().decode("utf-8")
    except Exception as e:
        st.error(f"تعذّر قراءة الملف المرفوع: {e}")

raw_json_input = st.text_area(
    "أو الصق / عدّل محتوى JSON هنا:",
    value=initial_json_text,
    height=280,
)

if st.button("🚀 تشغيل خط الإنتاج", type="primary"):
    try:
        parsed_spec = json.loads(raw_json_input)
        if not isinstance(parsed_spec, dict):
            st.error("يجب أن يكون محتوى JSON كائناً (Object) يبدأ بـ { وينتهي بـ }.")
        else:
            with st.spinner(f"جاري تنظيم المشاهد، توليد الصور، توليد الفيديو، وتشغيل محرك {ENGINE_CODE}..."):
                result = run_from_spec_data(
                    spec_data=parsed_spec,
                    project_name=project_name.strip() or "zino_film",
                    width=width,
                    height=height,
                )
            st.success("اكتمل تشغيل خط الإنتاج بنجاح!")
            st.session_state["last_result"] = result
    except json.JSONDecodeError as e:
        st.error(f"خطأ في صياغة JSON: {e}")
    except Exception as e:
        st.error(f"حدث خطأ أثناء التنفيذ: {e}")

last_result = st.session_state.get("last_result")
if last_result:
    st.divider()
    st.subheader("2. نتائج التشغيل وحالة اللقطات")

    workspace_path = Path(last_result["workspace"])
    manifest_path = Path(last_result["manifest"])
    plan_path = Path(last_result["compositing_plan"])

    st.write(f"**مسار مساحة العمل:** `{workspace_path}`")

    plan_data = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    seq_items = plan_data.get("shots") or plan_data.get("sequence") or []
    seq_map = {item.get("shot_id"): item for item in seq_items if isinstance(item, dict)}

    if plan_data:
        st.write(f"**محرك الحركة والتركيب:** `{plan_data.get('engine_code', ENGINE_CODE)}`")
        if plan_data.get("total_duration_sec") is not None:
            st.write(f"**المدة الإجمالية للتسلسل:** `{plan_data.get('total_duration_sec')}s`")

    generated_video_paths = []

    if manifest_path.exists():
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        shots = manifest_data.get("shots", [])

        for shot in shots:
            shot_id = shot.get("shot_id", "shot")
            title = shot.get("title", shot_id)
            gen_status = shot.get("generation_status", "UNKNOWN")
            detail = shot.get("status_detail", "")
            video_status = shot.get("video_status", "NOT_RUN")
            video_detail = shot.get("video_detail", "")
            seq_info = seq_map.get(shot_id, {})
            motion_status = seq_info.get("motion_status") or seq_info.get("status") or ("COMPOSED_ZTFDMVE" if plan_data else "READY_ZTFDMVE")
            frames_count = seq_info.get("frames_count", 0)
            outputs = shot.get("outputs", {})
            raw_rel = outputs.get("raw_visual", "")
            video_rel = outputs.get("video_clip", "")
            img_file = workspace_path / raw_rel if raw_rel else None
            vid_file = workspace_path / video_rel if video_rel else None

            with st.container(border=True):
                col1, col2 = st.columns([2, 1])
                with col1:
                    st.markdown(f"**{shot_id} — {title}**")
                    st.write(f"**حالة التوليد البصري:** `{gen_status}`")
                    if detail:
                        st.caption(detail)
                    st.write(f"**حالة توليد الفيديو (.mp4):** `{video_status}`")
                    if video_detail:
                        st.caption(video_detail)
                    st.write(f"**حالة محرك {ENGINE_CODE}:** `{motion_status}`")
                    if frames_count:
                        st.caption(f"عدد الإطارات المخططة: {frames_count}")
                with col2:
                    if img_file and img_file.exists() and img_file.stat().st_size > 0:
                        st.image(str(img_file), caption=raw_rel, use_container_width=True)
                    else:
                        st.info("لا توجد صورة مولّدة بعد لهذه اللقطة.")

                    if vid_file and vid_file.exists() and vid_file.stat().st_size > 0:
                        st.video(str(vid_file))
                        generated_video_paths.append(vid_file)

    if generated_video_paths:
        st.subheader("3. الفيديو المولّد")
        st.video(str(generated_video_paths[0]))
    else:
        st.info("لم يتم توليد ملف فيديو (.mp4) بعد؛ تأكد من إضافة FAL_KEY في Streamlit Secrets وتوفر صورة للقطة.")
    
