import os
import logging
import datetime
import base64
from typing import Dict, Any
from PIL import Image
import streamlit as st

from main_ai_researcher import main_ai_researcher
from painting_analysis_agent import PaintingAnalysisAgent

# ---------- 日志设置 ----------
def setup_logging():
    logs_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(logs_dir, exist_ok=True)
    current_date = datetime.datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    log_file = os.path.join(logs_dir, f"painting_restorer_{current_date}.log")

    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    root_logger.setLevel(logging.INFO)
    fh = logging.FileHandler(log_file, encoding="utf-8", mode="a")
    ch = logging.StreamHandler()
    fmt = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    fh.setFormatter(fmt)
    ch.setFormatter(fmt)
    root_logger.addHandler(fh)
    root_logger.addHandler(ch)
    logging.info("Logging system initialized for painting restorer")
    return log_file

setup_logging()

# ---------- 全局状态 ----------
if "painting_info" not in st.session_state:
    st.session_state.painting_info = {
        "image_path": None,
        "image_base64": None,
        "painting_name": "",
        "description": "",
        "analysis_result": None,
    }

analysis_agent = PaintingAnalysisAgent()

# ---------- 业务逻辑 ----------
def process_painting_image(uploaded_file, painting_name, description):
    if uploaded_file is None:
        return False

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    image_filename = f"ancient_painting_{timestamp}.png"
    image_path = os.path.join("uploads", image_filename)
    os.makedirs("uploads", exist_ok=True)

    img = Image.open(uploaded_file)
    img.save(image_path)

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()

    info = st.session_state.painting_info
    info["image_path"] = image_path
    info["image_base64"] = b64
    info["painting_name"] = painting_name if painting_name else "未命名古画"
    info["description"] = description if description else ""

    logging.info(f"Painting image processed: {image_path}")
    return True


def analyze_painting_with_agent():
    info = st.session_state.painting_info
    if not info["image_path"]:
        return "请先上传古画图片"

    try:
        result = analysis_agent.analyze_painting(
            info["image_path"], info["painting_name"], info["description"]
        )
        info["analysis_result"] = result
        return generate_detailed_report(result)
    except Exception as e:
        logging.error(f"Error analyzing painting: {str(e)}")
        return f"分析失败: {str(e)}"


def generate_detailed_report(analysis_result: Dict[str, Any]) -> str:
    info = st.session_state.painting_info
    report = ""
    report += "\n基本信息\n"
    report += f"- 作品名称: {info['painting_name']}\n"
    report += f"- 分析时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    report += f"- 作品描述: {info['description'] if info['description'] else '无'}\n"
    report += "\n---\n"
    report += "\n艺术风格与技法\n"
    report += f"{analysis_result.get('style_features', analysis_result.get('style', '暂无分析数据'))}\n"
    report += "\n---\n"
    report += "\n艺术流派与时代\n"
    report += f"- 艺术流派: {analysis_result.get('art_school', analysis_result.get('school', '未知'))}\n"
    report += f"- 创作年代: {analysis_result.get('era', '未知')}\n"
    report += f"- 作者推测: {analysis_result.get('author_guess', analysis_result.get('author', '佚名'))}\n"
    report += "\n---\n"
    report += "\n历史背景与文化内涵\n"
    report += f"{analysis_result.get('historical_context', analysis_result.get('background', '暂无详细历史背景'))}\n"
    report += "\n---\n"
    report += "\n损坏情况评估\n"
    report += f"{analysis_result.get('damage_assessment', '暂无损坏评估数据')}\n"
    report += "\n---\n"
    report += "\n修复建议\n"
    for i, s in enumerate(analysis_result.get('repair_suggestions', analysis_result.get('suggestions', [])), 1):
        report += f"{i}. {s}\n"
    report += "\n---\n"
    report += "\n文化艺术价值\n"
    report += f"{analysis_result.get('cultural_value', analysis_result.get('cultural_significance', '该作品具有重要的文化艺术价值'))}\n"
    report += "\n---\n"
    report += "\n相关作品参考\n"
    similar = analysis_result.get('similar_artworks', [])
    if similar:
        for i, a in enumerate(similar, 1):
            report += f"{i}. {a}\n"
    else:
        report += "暂无相关作品推荐\n"
    report += "\n---\n*报告由AI-Researcher古画分析系统自动生成*\n"
    return report


# ---------- 页面配置 ----------
st.set_page_config(page_title="InkSearch", page_icon="🖼", layout="wide", initial_sidebar_state="collapsed")

# ---------- 自定义主题 CSS ----------
st.markdown("""
<style>
.stApp { background-color: #353535; color: #FFFFFF; }
section[data-testid="stSidebar"] { display: none !important; }
.inksearch-title { font-family: 'Georgia', 'Times New Roman', serif; font-size:36px; font-weight:bold; color:#D4AF37; text-align:center; margin:10px 0 30px 0; letter-spacing:4px; }

[data-testid="stFileUploader"] {
    background-color: #43413F;
    border: 2px dashed #D4AF37;
    padding:20px 20px;
    margin-bottom: 20px;
}
[data-testid="stFileUploader"] label {
    color: #FFFFFF;
    font-weight: bold;
    font-size: 16px;
}

.stTextInput > div > div > input,
.stTextArea > div > div > textarea {
    background-color:#4D4B4A;
    border: 1px solid #D4AF37 !important;
    border-radius: 6px !important;
    color: #FFFFFF !important;
}
.stTextInput > div > div > input::placeholder,
.stTextArea > div > div > textarea::placeholder { color: #666666 !important; }
.stTextInput label, .stTextArea label { color: #FFFFFF !important; font-weight: bold; }

.stButton > button {
    background-color: #FADC9F !important;
    color: #000000 !important;
    border: none !important;
    border-radius: 6px !important;
    font-size: 18px !important;
    width: 740px;
    padding: 12px 0;
}
.stButton > button:hover { background-color: #C9A93F !important; }

.status-indicator { display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:8px; background-color:#4CAF50; }
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header { visibility: hidden; }

[data-testid="stVerticalBlock"]:has(.input-form-marker):not(:has([data-testid="stVerticalBlock"]:has(.input-form-marker))) {
    background-color: #43413F !important;
    border: 2px solid #D4D3D3 !important;
    padding: 10px 20px 20px 20px !important;
}

.result-box {
    background-color: #43413F;
    border: 1px solid #D4D3D3;
    border-radius: 8px;
    height: 750px;
    overflow: hidden;
    padding: 20px;
    position: relative;
    color: #FFFFFF;
    font-size: 14px;
    line-height: 1.6;
}
.result-box-full {
    background-color: #43413F;
    border: 1px solid #D4D3D3;
    border-radius: 8px;
    max-height: none;
    overflow: visible;
    padding: 20px;
    color: #FFFFFF;
    font-size: 14px;
    line-height: 1.6;
}
.full-btn {
    position: absolute;
    bottom: 12px;
    right: 16px;
    background-color: #FADC9F;
    color: #000000;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    font-size: 14px;
    cursor: pointer;
}
.full-btn:hover { background-color: #C9A93F; }
</style>
""", unsafe_allow_html=True)

# UI
st.markdown('<div class="inksearch-title">INKSEARCH</div>', unsafe_allow_html=True)

left, right = st.columns([1, 1])

with left:
    uploaded_file = st.file_uploader("上传古画图片", type=["png", "jpg", "jpeg", "bmp", "webp"])

    if uploaded_file is not None:
        st.image(uploaded_file, use_container_width=True)

    with st.container():
        st.markdown('<div class="input-form-marker"></div>', unsafe_allow_html=True)
        painting_name = st.text_input("作品名称", placeholder="请输入古画名称")
        description = st.text_area("作品描述", placeholder="请输入对古画的描述", height=100)

    if st.button("开始检索"):
        if uploaded_file is not None:
            ok = process_painting_image(uploaded_file, painting_name, description)
            if ok:
                st.session_state.analysis_done = False
                st.session_state.trigger_analysis = True
        else:
            st.warning("请先上传图片")
    
    if st.session_state.get("trigger_analysis"):
        st.session_state["trigger_analysis"] = False
        with st.spinner("正在分析中..."):
            report = analyze_painting_with_agent()
            st.session_state["report"] = report
            st.session_state["analysis_done"] = True
        st.rerun()
    
    if st.session_state.get("analysis_done") and st.session_state.get("report"):
        pass

with right:
    if st.session_state.get("analysis_done") and st.session_state.get("report"):
        report_html = st.session_state["report"].replace("\n", "<br>")
        if not st.session_state.get("show_full"):
            st.markdown(
                f'<div class="result-box">{report_html}'
                f'<form action=""><button type="submit" name="show_full" class="full-btn">完整资料</button></form>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button("show_full_btn", key="show_full"):
                st.session_state["show_full"] = True
                st.rerun()
        else:
            st.markdown(
                f'<div class="result-box-full">{report_html}</div>',
                unsafe_allow_html=True,
            )
            if st.button("收起", key="collapse_btn"):
                st.session_state["show_full"] = False
                st.rerun()
    else:
        pass

st.markdown("---")
st.markdown('<span class="status-indicator"></span> 就绪', unsafe_allow_html=True)
