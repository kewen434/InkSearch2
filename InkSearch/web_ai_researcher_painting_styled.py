import os
import logging
import datetime
import base64
from typing import Dict, Any, List, Optional
from PIL import Image
import requests
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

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
        "text_search_keyword": "",
        "text_search_result": "",
        "doubao_search_result": "",
    }

SEARCH_OVERVIEW_URL = "https://api.quanku.art/cag2.AIRecommendation/searchOverview"
RESOURCE_DETAIL_URL = "https://api.quanku.art/cag2.ResourceService/getResource"
SEARCH_TOKEN = "ag6lAxV1HWdsVz0yZ5JOoKG.0ufpVv2gz6DS90uwWAo7wg=="
SEARCH_CATEGORIES = ["SHIYARTIST", "HUIA", "SHIY", "PHOTO", "ALBUM", "ARTICAL"]
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Content-Type": "application/json;charset=UTF-8",
    "Referer": "https://g2.ltfc.net/",
    "Origin": "https://g2.ltfc.net",
}
DOUBAO_API_KEY = (
    os.getenv("ARK_API_KEY")
    or os.getenv("DOUBAO_API_KEY")
    or ""
).strip()
DOUBAO_API_BASE = os.getenv(
    "DOUBAO_API_BASE",
    "https://ark.cn-beijing.volces.com/api/v3",
).rstrip("/")
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "Doubao-Seed-2.0-lite").strip()
DOUBAO_USE_WEB_SEARCH = os.getenv("DOUBAO_USE_WEB_SEARCH", "true").strip().lower() != "false"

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
    info["text_search_keyword"] = painting_name.strip()
    info["description"] = description if description else ""

    logging.info(f"Painting image processed: {image_path}")
    return True


def analyze_painting_with_agent():
    info = st.session_state.painting_info
    if not info["image_path"]:
        return "请先上传古画图片"

    try:
        from painting_analysis_agent import PaintingAnalysisAgent

        analysis_agent = PaintingAnalysisAgent()
        result = analysis_agent.analyze_painting(
            info["image_path"], info["painting_name"], info["description"]
        )
        info["analysis_result"] = result
        return generate_detailed_report(result)
    except Exception as e:
        logging.error(f"Error analyzing painting: {str(e)}")
        return generate_analysis_error_report(str(e))


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(clean_text(item) for item in value if clean_text(item))
    return str(value).strip()


def get_api_data(name: str) -> Optional[Dict[str, Any]]:
    payload = {
        "page": {"skip": 0, "limit": 24},
        "keyword": name,
        "categories": SEARCH_CATEGORIES,
        "filters": [],
        "token": SEARCH_TOKEN,
        "context": {
            "tourToken": SEARCH_TOKEN,
            "appKey": "CAGWEB",
            "appSec": "ZETYK0B8KTQB41KYWA2",
            "tdid": "ag6dRhV1HWdsVPGG",
            "appVersion": "",
        },
    }

    try:
        response = requests.post(
            SEARCH_OVERVIEW_URL,
            headers=REQUEST_HEADERS,
            json=payload,
            timeout=15,
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logging.error("Search overview request failed: %s", e)
        return None


def normalize_search_item(raw_item: Dict[str, Any]) -> Optional[Dict[str, str]]:
    field_configs = [
        ("huia", "绘画", "name", "thumbTileUrl"),
        ("shiy", "书艺", "title", "thumbTileUrl"),
        ("photo", "图片", "title", "snapUrl"),
        ("book", "书籍", "title", "snapUrl"),
        ("artical", "文章", "title", "coverPic"),
        ("resourceAlbum", "图集", "name", "coverUrl"),
    ]

    for field_name, item_type, title_key, image_key in field_configs:
        work = raw_item.get(field_name)
        if not isinstance(work, dict):
            continue

        return {
            "类型": item_type,
            "名称": clean_text(work.get(title_key) or work.get("name") or work.get("title")),
            "编号": clean_text(work.get("Id") or work.get("id")),
            "作者": clean_text(work.get("author") or work.get("creator")),
            "朝代": clean_text(work.get("age") or work.get("ageDetail")),
            "收藏机构": clean_text(work.get("owner")),
            "描述": clean_text(work.get("desc") or work.get("digest")),
            "图片链接": clean_text(work.get(image_key) or work.get("thumbTileUrl") or work.get("snapUrl")),
        }

    return None


def parse_data(api_data: Dict[str, Any], search_name: str = "") -> List[Dict[str, str]]:
    results = []
    seen_ids = set()

    for category in api_data.get("categoryList", []):
        for raw_item in category.get("data", []):
            item = normalize_search_item(raw_item)
            if not item:
                continue

            item_key = item.get("编号") or f"{item.get('类型')}::{item.get('名称')}::{item.get('图片链接')}"
            if item_key in seen_ids:
                continue

            seen_ids.add(item_key)
            results.append(item)

    return results


def get_detail(item_id: str) -> Optional[Dict[str, Any]]:
    if not item_id:
        return None

    try:
        response = requests.post(
            RESOURCE_DETAIL_URL,
            headers=REQUEST_HEADERS,
            json={"id": item_id},
            timeout=10,
        )
        response.raise_for_status()
        return response.json().get("data")
    except Exception as e:
        logging.warning("Detail request failed for %s: %s", item_id, e)
        return None


def extract_detail_resource(detail_data: Dict[str, Any]) -> Dict[str, Any]:
    for field_name in ("huia", "shiy", "suha", "photo", "book", "artical", "resourceAlbum"):
        resource = detail_data.get(field_name)
        if isinstance(resource, dict):
            return resource
    return detail_data


def format_detail_lines(detail_data: Dict[str, Any]) -> List[str]:
    resource = extract_detail_resource(detail_data)
    lines = []

    field_labels = [
        ("desc", "详情"),
        ("digest", "摘要"),
        ("tags", "标签"),
        ("mediaType", "材质"),
        ("materialType", "设色"),
        ("styleType", "形制"),
        ("size", "尺寸"),
        ("areaSize", "尺寸"),
        ("commentInfo", "题跋"),
        ("stampInfo", "钤印"),
        ("ownerStampInfo", "藏印"),
        ("referenceBook", "著录"),
    ]

    for field_name, label in field_labels:
        value = clean_text(resource.get(field_name))
        if value:
            lines.append(f"{label}: {value}")

    return lines


def search_text_resources(painting_name: str) -> str:
    keyword = painting_name.strip()
    if not keyword:
        return "请输入作品名称后再进行网页检索。"

    logging.info("Searching ltfc.net with keyword: %s", keyword)

    try:
        api_data = get_api_data(keyword)
        if not api_data:
            return "网页检索失败：无法获取数据。"

        parsed = parse_data(api_data, keyword)
        if not parsed:
            return f"未找到与「{keyword}」相关的画作。"

        # 取第一条精确匹配结果，获取详情
        first_match = parsed[0]
        item_id = first_match.get("编号", "")
        detail_text = ""
        if item_id:
            detail_data = get_detail(item_id)
            if detail_data:
                detail_lines = format_detail_lines(detail_data)
                if detail_lines:
                    detail_text = "\n".join(f"   {line}" for line in detail_lines)

        lines = [f"搜索关键词: {keyword}", f"共找到 {len(parsed)} 条结果:", ""]
        for i, item in enumerate(parsed, 1):
            parts = [f"{i}. {item.get('名称', '')}"]
            if item.get("类型"):
                parts.append(f"   类型: {item['类型']}")
            if item.get("编号"):
                parts.append(f"   编号: {item['编号']}")
            if item.get("作者"):
                parts.append(f"   作者: {item['作者']}")
            if item.get("朝代"):
                parts.append(f"   朝代: {item['朝代']}")
            if item.get("收藏机构"):
                parts.append(f"   收藏: {item['收藏机构']}")
            if item.get("描述"):
                parts.append(f"   描述: {item['描述']}")
            if item.get("图片链接"):
                parts.append(f"   图片: {item['图片链接']}")
            # 第一条结果附带详情
            if i == 1 and detail_text:
                parts.append(detail_text.strip())
            lines.append("\n".join(parts))

        return "\n\n".join(lines)
    except Exception as e:
        logging.error("Search failed: %s", str(e))
        return f"网页检索失败: {str(e)}"


def extract_doubao_response_text(data: Any) -> str:
    if isinstance(data, str):
        return data.strip()
    if isinstance(data, list):
        parts = [extract_doubao_response_text(item) for item in data]
        return "\n".join(part for part in parts if part)
    if not isinstance(data, dict):
        return ""

    for key in ("output_text", "text", "content"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    if "choices" in data:
        return extract_doubao_response_text(data.get("choices"))
    if "message" in data:
        return extract_doubao_response_text(data.get("message"))
    if "output" in data:
        return extract_doubao_response_text(data.get("output"))

    parts = []
    for value in data.values():
        text = extract_doubao_response_text(value)
        if text:
            parts.append(text)
    return "\n".join(parts)


def search_doubao_resources(painting_name: str) -> str:
    keyword = painting_name.strip()
    if not keyword:
        return "请输入作品名称后再进行豆包搜索。"
    if not DOUBAO_API_KEY:
        return "豆包搜索失败：未配置 ARK_API_KEY 或 DOUBAO_API_KEY。"

    prompt = f"""
请围绕古代书画作品「{keyword}」整理可用于鉴赏与检索的资料。

要求：
1. 优先说明作品名称、作者、朝代、题材、收藏机构、材质形制等基础信息。
2. 简要补充画面内容、艺术风格、相关背景或可疑同名作品。
3. 如果信息不能确认，请明确写“未能确认”或“可能”，不要编造确定结论。
4. 输出用中文，控制在 500 字以内，适合直接显示在网页检索结果下方。
"""

    payload = {
        "model": DOUBAO_MODEL,
        "input": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            "你是中国古代书画资料检索助手。请结合联网搜索结果和常识，"
                            "只根据用户给出的画作名称整理可靠、克制的资料。\n\n"
                            f"{prompt}"
                        ),
                    }
                ],
            },
        ],
        "temperature": 0.2,
        "max_output_tokens": 1000,
    }
    if DOUBAO_USE_WEB_SEARCH:
        payload["tools"] = [{"type": "web_search"}]

    headers = {
        "Authorization": f"Bearer {DOUBAO_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            f"{DOUBAO_API_BASE}/responses",
            headers=headers,
            json=payload,
            timeout=30,
        )
        if not response.ok:
            error_text = response.text.strip()
            if len(error_text) > 600:
                error_text = error_text[:600] + "..."
            if "ModelNotOpen" in error_text:
                return (
                    f"豆包搜索失败：当前方舟账号未开通模型 {DOUBAO_MODEL}。"
                    "请在 .env 中把 DOUBAO_MODEL 改为方舟控制台已开通的模型名或接入点 ID。"
                )
            return f"豆包搜索失败: HTTP {response.status_code} {error_text}"

        data = response.json()
        content = extract_doubao_response_text(data)
        return content.strip() or "豆包搜索未返回内容。"
    except Exception as e:
        logging.error("Doubao search failed: %s", e)
        return f"豆包搜索失败: {str(e)}"


def append_text_search_result(report: str) -> str:
    info = st.session_state.painting_info
    text_search_result = info.get("text_search_result", "")
    doubao_search_result = info.get("doubao_search_result", "")
    if text_search_result:
        report += "\n---\n"
        report += "\n网页检索结果\n"
        report += f"{text_search_result}\n"
    if doubao_search_result:
        report += "\n---\n"
        report += "\n豆包搜索结果\n"
        report += f"{doubao_search_result}\n"
    return report


def generate_analysis_error_report(error_message: str) -> str:
    info = st.session_state.painting_info
    report = ""
    report += "\n基本信息\n"
    report += f"- 作品名称: {info['painting_name']}\n"
    report += f"- 分析时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    report += f"- 作品描述: {info['description'] if info['description'] else '无'}\n"
    report = append_text_search_result(report)
    report += "\n---\n"
    report += "\n图像分析状态\n"
    report += f"分析失败: {error_message}\n"
    report += "\n---\n*报告由AI-Researcher古画分析系统自动生成*\n"
    return report


def generate_detailed_report(analysis_result: Dict[str, Any]) -> str:
    info = st.session_state.painting_info
    report = ""
    report += "\n基本信息\n"
    report += f"- 作品名称: {info['painting_name']}\n"
    report += f"- 分析时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    report += f"- 作品描述: {info['description'] if info['description'] else '无'}\n"
    report = append_text_search_result(report)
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
    overflow-y: auto;
    overflow-x: hidden;
    padding: 20px 20px 72px 20px;
    position: relative;
    color: #FFFFFF;
    font-size: 14px;
    line-height: 1.6;
}
.result-box-full {
    background-color: #43413F;
    border: 1px solid #D4D3D3;
    border-radius: 8px;
    max-height: 80vh;
    overflow-y: auto;
    overflow-x: hidden;
    padding: 20px;
    color: #FFFFFF;
    font-size: 14px;
    line-height: 1.6;
}
.result-box::-webkit-scrollbar,
.result-box-full::-webkit-scrollbar {
    width: 10px;
}
.result-box::-webkit-scrollbar-track,
.result-box-full::-webkit-scrollbar-track {
    background: #3B3938;
}
.result-box::-webkit-scrollbar-thumb,
.result-box-full::-webkit-scrollbar-thumb {
    background: #D4AF37;
    border-radius: 8px;
}
.result-box::-webkit-scrollbar-thumb:hover,
.result-box-full::-webkit-scrollbar-thumb:hover {
    background: #FADC9F;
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
        if uploaded_file is None:
            st.warning("请先上传图片")
        elif not painting_name.strip():
            st.warning("请输入作品名称")
        else:
            ok = process_painting_image(uploaded_file, painting_name, description)
            if ok:
                st.session_state.painting_info["text_search_keyword"] = painting_name.strip()
                st.session_state.painting_info["text_search_result"] = ""
                st.session_state.painting_info["doubao_search_result"] = ""
                st.session_state.analysis_done = False
                st.session_state.trigger_analysis = True
    
    if st.session_state.get("trigger_analysis"):
        st.session_state["trigger_analysis"] = False
        with st.spinner("正在检索中..."):
            info = st.session_state.painting_info
            keyword = info.get("text_search_keyword", "")
            info["text_search_result"] = search_text_resources(keyword)
            info["doubao_search_result"] = search_doubao_resources(keyword)
            # report = analyze_painting_with_agent()
            report = append_text_search_result("")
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
