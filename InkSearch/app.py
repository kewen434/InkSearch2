import os
import logging
import datetime
import base64
import re
from typing import Dict, Any, List, Optional
from PIL import Image
import random
import numpy as np
import cv2
import requests
import markdown
from flask import Flask, Response, render_template, request, jsonify
from werkzeug.exceptions import RequestEntityTooLarge

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# ---------- Logging ----------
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

# ---------- Constants ----------
SEARCH_OVERVIEW_URL = "https://api.quanku.art/cag2.AIRecommendation/searchOverview"
RESOURCE_DETAIL_URL = "https://api.quanku.art/cag2.ResourceService/getResource"
LOCAL_SEARCH_PAGE_URL = "https://api.quanku.art/cag2.HdpSliceService/search"
SEARCH_TOKEN = "ag6lAxV1HWdsVz0yZ5JOoKG.0ufpVv2gz6DS90uwWAo7wg=="
LOCAL_SEARCH_TOKEN = "ag6lAxV1HWdsVz0yZ5JOoKG.0ufpVv2gz6DS90uwWAo7wg=="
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
DOUBAO_MAX_OUTPUT_TOKENS = int(os.getenv("DOUBAO_MAX_OUTPUT_TOKENS", "4200"))

# ---------- Business Logic ----------
def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(clean_text(item) for item in value if clean_text(item))
    return str(value).strip()


def get_api_data(
    name: str,
    url: str = SEARCH_OVERVIEW_URL,
    token: str = SEARCH_TOKEN,
) -> Optional[Dict[str, Any]]:
    payload = {
        "page": {"skip": 0, "limit": 24},
        "keyword": name,
        "categories": SEARCH_CATEGORIES,
        "filters": [],
        "token": token,
        "context": {
            "tourToken": token,
            "appKey": "CAGWEB",
            "appSec": "ZETYK0B8KTQB41KYWA2",
            "tdid": "ag6dRhV1HWdsVPGG",
            "appVersion": "",
        },
    }
    try:
        response = requests.post(
            url,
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
请围绕中国古代书画作品「{keyword}」搜集尽可能多的，可用于该画作修复的参考资料。

要求：
1. 画风画派：检索历代画品、画录、古籍文献中对该作者的笔墨技法、绘画风格、创作特征的权威记载。
2. 材质工艺：重点核查画作画绢、颜料、纸张等原材料属性，检索《芥子园画传》等古籍中对应朝代书画材质、织造工艺记载。
3. 装裱规范：检索《装潢志》等传统装裱典籍及古画制式资料，明确该画作对应时代的标准装裱形制、工艺、格式，为修复后重装、还原原作样貌提供参考。
4. 受损评估：结合文物病害行业标准文献等资料，梳理该画作的受损情况，病害类型、损伤特征，同时检索可考证的文物受损历史记载。
5. 文化内涵：挖掘画作承载的历史背景、文化典故、题材寓意（如经典故事、人文意象等），精准还原原作画意，保障补绘、修复过程贴合原作文化内核，不偏离创作本意。
6. 格式篇幅规范：全程使用中文输出，信息充分、聚焦修复实操用途，剔除无关冗余内容。

输出限制：
1. 只输出「画风画派、材质工艺、装裱规范、受损评估、文化内涵」五个章节。
2. 不要列出网页检索结果列表，不要介绍同名、相似或相关画作。
3. 不要输出第2条、第3条等候选网页结果；无法确认的内容请写“待考”。
4. 每个章节至少写300个中文字符，分成2到3个自然段，不要只写一句总结。
5. 每个章节都要包含：可考资料、修复判断、实际操作参考三个层面的内容。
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
                            "你是中国古代书画资料检索助手。请结合联网搜索结果，"
                            "只根据用户给出的画作名称整理可靠、克制的资料。\n\n"
                            f"{prompt}"
                        ),
                    }
                ],
            },
        ],
        "temperature": 0.2,
        "max_output_tokens": DOUBAO_MAX_OUTPUT_TOKENS,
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
            timeout=90,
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


REPORT_SECTIONS = ["画风画派", "材质工艺", "装裱规范", "受损评估", "文化内涵"]


def first_non_empty(*values: Any) -> str:
    for value in values:
        text = clean_text(value)
        if text:
            return text
    return "待考"


def get_detail_value(detail_data: Optional[Dict[str, Any]], *field_names: str) -> str:
    if not detail_data:
        return ""
    resource = extract_detail_resource(detail_data)
    for field_name in field_names:
        value = clean_text(resource.get(field_name))
        if value:
            return value
    return ""


def sanitize_report_text(text: str) -> str:
    if not text:
        return ""

    blocked_patterns = [
        r"^\s*(网页)?检索结果[:：]?.*$",
        r"^\s*第\s*[二三四五六七八九十2-9]\s*条.*$",
        r"^\s*\d+\.\s*[^。；;]{0,40}(相关作品|相似作品|检索结果).*$",
        r".*网页检索到的第\s*[二三四五六七八九十2-9]\s*条.*",
    ]
    kept_lines = []
    for line in text.splitlines():
        if any(re.search(pattern, line) for pattern in blocked_patterns):
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines).strip()


def parse_doubao_sections(doubao_text: str) -> Dict[str, str]:
    sanitized = sanitize_report_text(doubao_text)
    sections = {section: "" for section in REPORT_SECTIONS}

    heading_pattern = re.compile(
        r"(?:^|\n)\s*(?:#{1,6}\s*)?(?:\d+[\.、]\s*)?"
        r"(画风画派|材质工艺|装裱规范|受损评估|文化内涵)\s*[:：]?\s*"
    )
    matches = list(heading_pattern.finditer(sanitized))
    if matches:
        for index, match in enumerate(matches):
            section_name = match.group(1)
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(sanitized)
            sections[section_name] = sanitized[start:end].strip()

    if not any(sections.values()) and sanitized:
        sections["画风画派"] = sanitized

    for section_name in REPORT_SECTIONS:
        if not sections[section_name]:
            sections[section_name] = "未检索到足够可靠资料，建议结合馆藏记录、著录文献与实物病害勘察进一步核验。"
    return sections


class ReportAgent:
    """Builds a focused painting report from web search and Doubao search."""

    def search_web_target(self, painting_name: str) -> Dict[str, Any]:
        keyword = painting_name.strip()
        result = {"target": None, "detail": None, "related": []}
        if not keyword:
            return result

        api_data = get_api_data(keyword)
        if not api_data:
            return result

        parsed = parse_data(api_data, keyword)
        if not parsed:
            return result

        target = parsed[0]
        detail = None
        item_id = target.get("编号", "")
        if item_id:
            detail = get_detail(item_id)

        related = [item for item in parsed[1:10] if item.get("图片链接")]
        if len(related) > 6:
            related = random.sample(related, 6)

        result.update({"target": target, "detail": detail, "related": related})
        return result

    def build_basic_info(
        self,
        painting_name: str,
        description: str,
        target: Optional[Dict[str, str]],
        detail: Optional[Dict[str, Any]],
        image_path: Optional[str],
    ) -> Dict[str, str]:
        target = target or {}
        return {
            "朝代": first_non_empty(target.get("朝代"), get_detail_value(detail, "age", "ageDetail")),
            "作者": first_non_empty(target.get("作者"), get_detail_value(detail, "author", "creator")),
            "材质": first_non_empty(get_detail_value(detail, "mediaType", "materialType"), "待考"),
            "形制": first_non_empty(get_detail_value(detail, "styleType"), target.get("类型")),
            "尺寸": first_non_empty(get_detail_value(detail, "size", "areaSize")),
            "藏印": first_non_empty(get_detail_value(detail, "ownerStampInfo", "stampInfo")),
            "作品名称": first_non_empty(target.get("名称"), painting_name),
            "收藏机构": first_non_empty(target.get("收藏机构")),
            "作品描述": description.strip() or first_non_empty(target.get("描述"), get_detail_value(detail, "desc", "digest")),
            "图片": "已上传" if image_path else "未上传",
        }

    def build_report(
        self,
        painting_name: str,
        description: str,
        image_path: Optional[str],
        web_result: Dict[str, Any],
        doubao_text: str,
    ) -> str:
        basic = self.build_basic_info(
            painting_name,
            description,
            web_result.get("target"),
            web_result.get("detail"),
            image_path,
        )
        sections = parse_doubao_sections(doubao_text)
        generated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        report = f"""<section class="report-basic-info">
<h2>基本信息</h2>
<dl>
<dt>作品名称</dt><dd>{basic['作品名称']}</dd>
<dt>收藏机构</dt><dd>{basic['收藏机构']}</dd>
<dt>作品描述</dt><dd>{basic['作品描述']}</dd>
</dl>
</section>

<table class="report-meta-table">
<tbody>
<tr>
<th>朝代</th><td>{basic['朝代']}</td>
<th>作者</th><td>{basic['作者']}</td>
<th>材质</th><td>{basic['材质']}</td>
</tr>
<tr>
<th>形制</th><td>{basic['形制']}</td>
<th>尺寸</th><td>{basic['尺寸']}</td>
<th>藏印</th><td>{basic['藏印']}</td>
</tr>
</tbody>
</table>

# 一、画风画派

{sections['画风画派']}

# 二、材质工艺

{sections['材质工艺']}

# 三、装裱规范

{sections['装裱规范']}

# 四、受损评估

{sections['受损评估']}

# 五、文化内涵

{sections['文化内涵']}

---
*报告由 ReportAgent 检索生成*
"""
        return sanitize_report_text(report)

    def generate(self, painting_name: str, description: str = "", image_path: Optional[str] = None) -> Dict[str, Any]:
        web_result = self.search_web_target(painting_name)
        doubao_text = search_doubao_resources(painting_name)
        report = self.build_report(painting_name, description, image_path, web_result, doubao_text)
        report_html = markdown.markdown(report, extensions=["tables", "fenced_code", "nl2br"])
        return {
            "report_text": report,
            "report_html": report_html,
            "related_paintings": web_result.get("related", []),
        }


def append_text_search_result(report: str, text_search_result: str, doubao_search_result: str) -> str:
    if text_search_result:
        report += "\n---\n"
        report += "\n网页检索结果\n"
        report += f"{text_search_result}\n"
    if doubao_search_result:
        report += "\n---\n"
        report += "\n豆包搜索结果\n"
        report += f"{doubao_search_result}\n"
    return report


# ---------- Flask App ----------
app = Flask(__name__)
app.config["MAX_FORM_MEMORY_SIZE"] = 8 * 1024 * 1024


@app.errorhandler(RequestEntityTooLarge)
def handle_request_too_large(_error):
    return jsonify({"error": "上传图片过大，请先裁剪或压缩后再试。"}), 413


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/search", methods=["POST"])
def search():
    painting_name = request.form.get("painting_name", "").strip()
    description = request.form.get("description", "").strip()
    uploaded_file = request.files.get("image")

    if not painting_name:
        return jsonify({"error": "请输入作品名称"}), 400

    image_path = None
    image_base64 = None
    if uploaded_file and uploaded_file.filename:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        image_filename = f"ancient_painting_{timestamp}.png"
        image_path = os.path.join("uploads", image_filename)
        os.makedirs("uploads", exist_ok=True)

        img = Image.open(uploaded_file)
        img.save(image_path)

        with open(image_path, "rb") as f:
            image_base64 = base64.b64encode(f.read()).decode()

        logging.info(f"Painting image processed: {image_path}")

    agent = ReportAgent()
    agent_result = agent.generate(
        painting_name=painting_name,
        description=description,
        image_path=image_path,
    )

    return jsonify({
        "report_html": agent_result["report_html"],
        "report_text": agent_result["report_text"],
        "related_paintings": agent_result["related_paintings"],
    })


@app.route("/image-proxy")
def image_proxy():
    image_url = request.args.get("url", "").strip()
    if not image_url.startswith(("http://", "https://")):
        return jsonify({"error": "Invalid image URL"}), 400

    try:
        response = requests.get(
            image_url,
            headers=REQUEST_HEADERS,
            timeout=15,
        )
        response.raise_for_status()
    except Exception as e:
        logging.warning("Image proxy failed for %s: %s", image_url, e)
        return jsonify({"error": "Image proxy failed"}), 502

    content_type = response.headers.get("Content-Type", "image/jpeg")
    if not content_type.lower().startswith("image/"):
        content_type = "image/jpeg"

    return Response(
        response.content,
        content_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


_HIST_SIZE = [32, 32]
_HIST_RANGES = [0, 180, 0, 256]
_HIST_CHANNELS = [0, 1]
_RESIZE_DIM = (256, 256)


def compute_hist(image_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return np.array([])
    img = cv2.resize(img, _RESIZE_DIM)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], _HIST_CHANNELS, None, _HIST_SIZE, _HIST_RANGES)
    cv2.normalize(hist, hist)
    return hist


def hist_similarity(h1: np.ndarray, h2: np.ndarray) -> float:
    if h1.size == 0 or h2.size == 0:
        return 0.0
    return float(cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL))


@app.route("/local-search", methods=["POST"])
def local_search():
    keyword = "鸟"

    user_image_data = request.form.get("image_base64", "")
    user_hist = None
    if user_image_data:
        try:
            user_image_bytes = base64.b64decode(user_image_data.split(",", 1)[-1])
            user_hist = compute_hist(user_image_bytes)
        except Exception as e:
            logging.warning("Failed to compute user image histogram: %s", e)

    payload = {
        "page": {"skip": 0, "limit": 80},
        "keyword": keyword,
        "categories": [],
        "filters": [],
        "token": LOCAL_SEARCH_TOKEN,
        "context": {
            "tourToken": LOCAL_SEARCH_TOKEN,
            "appKey": "CAGWEB",
            "appSec": "ZETYK0B8KTQB41KYWA2",
            "tdid": "ag6dRhV1HWdsVPGG",
            "appVersion": "",
        },
    }
    try:
        resp = requests.post(
            LOCAL_SEARCH_PAGE_URL,
            headers=REQUEST_HEADERS,
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        api_data = resp.json()
    except Exception as e:
        logging.error("HdpSlice search failed: %s", e)
        return jsonify({"error": "局部检索失败：无法获取数据。"}), 502

    items = []
    seen_ids = set()
    animal_data = api_data.get("map", {}).get("动物", {})
    for entry in animal_data.get("data", []):
        entry_id = entry.get("Id", "")
        if entry_id in seen_ids:
            continue
        seen_ids.add(entry_id)
        tags = entry.get("tags", [])
        if keyword not in tags and not any(keyword in t for t in tags):
            continue
        screenshot = entry.get("screenshot", "")
        if not screenshot:
            continue
        items.append({
            "title": entry.get("title", ""),
            "tags": tags,
            "screenshot": screenshot,
            "age": entry.get("age", ""),
            "author": entry.get("author", ""),
        })
        if len(items) >= 30:
            break

    if user_hist is not None:
        for item in items:
            try:
                img_resp = requests.get(item["screenshot"], headers=REQUEST_HEADERS, timeout=8)
                img_resp.raise_for_status()
                candidate_hist = compute_hist(img_resp.content)
                item["similarity"] = hist_similarity(user_hist, candidate_hist)
            except Exception:
                item["similarity"] = 0.0
        items.sort(key=lambda x: x.get("similarity", 0.0), reverse=True)

    picked = items[:9]

    return jsonify({
        "keyword": keyword,
        "total": len(items),
        "items": picked,
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
