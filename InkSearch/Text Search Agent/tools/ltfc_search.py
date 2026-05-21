import sys
import os
import json
import logging
import re
import requests
from typing import List, Dict, Optional, Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Support importing from "Text Search Agent" folder (name with spaces)
_this_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_parent_dir = os.path.dirname(_this_dir)
if _parent_dir not in sys.path:
    sys.path.insert(0, _parent_dir)
if _this_dir not in sys.path:
    sys.path.insert(0, _this_dir)

import constant as _constant

SEARCH_BASE_URL = _constant.SEARCH_BASE_URL
SEARCH_API_BASE = _constant.SEARCH_API_BASE
API_APP_KEY = _constant.API_APP_KEY
API_APP_SEC = _constant.API_APP_SEC

logger = logging.getLogger(__name__)

_DYNASTIES = [
    "北宋", "南宋", "五代十国", "五代", "南北朝", "三国", "西晋", "东晋",
    "唐", "宋", "元", "明", "清", "隋", "晋", "汉", "辽", "金", "西夏",
    "近代", "现代", "当代",
]

_SEARCH_CATEGORIES = [
    "HUIA", "SUFA", "ALBUM", "ARTIST", "SHIY", "SHIYARTIST",
    "WESTART", "BOOK", "WENWU", "PHOTO", "ARTICAL",
]

_API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Content-Type": "application/json;charset=UTF-8",
    "Referer": "https://g2.ltfc.net/",
    "Origin": "https://g2.ltfc.net",
}

_TYPE_FIELD_MAP = {
    "huia": {"name": "name", "author": "author", "dynasty": "age", "museum": "owner", "image": "thumbTileUrl"},
    "suha": {"name": "name", "author": "author", "dynasty": "age", "museum": "owner", "image": "thumbTileUrl"},
    "photo": {"name": "title", "author": "author", "image": "snapUrl"},
    "book": {"name": "title", "author": "author", "image": "snapUrl"},
    "artical": {"name": "title", "author": "author", "image": "coverPic"},
    "shiy": {"name": "title", "author": "author", "image": "snapUrl"},
}


class LtfcSearcher:
    """中华珍宝馆 (g2.ltfc.net) 画作检索工具

    直接调用 api.quanku.art 接口搜索，无需浏览器。
    """

    def __init__(self, headless: bool = None):
        self._session = requests.Session()
        self._session.headers.update(_API_HEADERS)
        self._token = ""
        self._tdid = ""

    def _acquire_token(self) -> None:
        """从 g2.ltfc.net 页面获取 RSC token，再注册设备获取 tdid。"""
        if self._token and self._tdid:
            return

        resp = self._session.get(SEARCH_BASE_URL + "/", timeout=15)
        body = resp.text

        token_match = re.search(r'"token"\s*:\s*"([^"]+)"', body)
        if not token_match:
            raise RuntimeError("无法从页面获取 token")
        self._token = token_match.group(1)

        reg_payload = {
            "registerInfo": {
                "type": "MONITOR",
                "brand": "unknown",
                "deviceName": "unknown_pc",
                "pixSize": {"width": 1280, "height": 800},
            },
            "token": "",
            "context": {
                "tourToken": "",
                "appKey": API_APP_KEY,
                "appSec": API_APP_SEC,
                "tdid": "",
                "appVersion": "",
            },
        }
        resp = self._session.post(
            f"{SEARCH_API_BASE}/cag2.TouristDeviceService/registerDevice",
            json=reg_payload,
            timeout=15,
        )
        reg_data = resp.json()
        self._tdid = reg_data.get("tdid", "")

    def _api_context(self) -> Dict:
        return {
            "tourToken": self._token,
            "appKey": API_APP_KEY,
            "appSec": API_APP_SEC,
            "tdid": self._tdid,
            "appVersion": "",
        }

    # ------------------------------------------------------------------
    # 搜索
    # ------------------------------------------------------------------

    def search(self, keyword: str, search_type: str = "SOURCE") -> Dict:
        """搜索画作

        Args:
            keyword: 搜索关键词（画作名称）
            search_type: 搜索类型 (SOURCE / SUHA / SHIY / BOOK / ARTICLE 等)

        Returns:
            dict: {"keyword", "search_type", "total", "results": [...]}
        """
        self._acquire_token()

        payload = {
            "page": {"skip": 0, "limit": 24},
            "keyword": keyword,
            "categories": _SEARCH_CATEGORIES,
            "filters": [],
            "token": self._token,
            "context": self._api_context(),
        }

        logger.info("API search: %s", keyword)
        resp = self._session.post(
            f"{SEARCH_API_BASE}/cag2.AIRecommendation/searchOverview",
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        results = self._parse_api_results(data)
        return {
            "keyword": keyword,
            "search_type": search_type,
            "total": len(results),
            "results": results,
        }

    def _parse_api_results(self, api_data: Dict) -> List[Dict]:
        """从 searchOverview 响应中解析搜索结果"""
        results = []
        category_list = api_data.get("categoryList", [])

        for category in category_list:
            items = category.get("data", [])
            for item in items:
                parsed = self._parse_api_item(item)
                if parsed:
                    results.append(parsed)
        return results

    def _parse_api_item(self, item: Dict) -> Optional[Dict]:
        """解析单条 API 结果，适配不同藏品类型"""
        for type_key, fields in _TYPE_FIELD_MAP.items():
            work = item.get(type_key)
            if not work:
                continue

            name = (work.get(fields["name"]) or "").strip()
            if not name:
                continue

            author = (work.get(fields.get("author", "")) or "").strip()
            dynasty = (work.get(fields.get("dynasty", "")) or "").strip()
            museum = (work.get(fields.get("museum", "")) or "").strip()
            image = (work.get(fields.get("image", "")) or "").strip()
            item_id = (work.get("Id") or "").strip()

            url = ""
            if item_id and type_key in ("huia", "suha"):
                view_source = "SUHA" if type_key == "huia" else type_key
                url = f"{SEARCH_BASE_URL}/view/{view_source}/{item_id}?originType=SOURCE_SEARCH"

            return {
                "title": name,
                "author": author,
                "dynasty": dynasty,
                "museum": museum,
                "image": image,
                "id": item_id,
                "type": type_key,
                "url": url,
                "description": name,
            }
        return None

    # ------------------------------------------------------------------
    # 详情
    # ------------------------------------------------------------------

    def search_detail(self, keyword: str, search_type: str = "ALL_SOURCE") -> Dict:
        """搜索关键词，获取第一条结果的详情。"""
        self._acquire_token()

        search_result = self.search(keyword, search_type)
        if not search_result["results"]:
            return {
                "keyword": keyword,
                "search_type": search_type,
                "total": 0,
                "results": [],
                "detail": {},
                "error": "未找到相关作品",
            }

        first = search_result["results"][0]
        item_id = first.get("id", "")
        if not item_id:
            return {
                "keyword": keyword,
                "search_type": search_type,
                "total": 1,
                "results": [first],
                "detail": {"title": first["title"], "formatted_text": first["title"]},
            }

        detail = self._get_detail_with_api(item_id, first)
        return {
            "keyword": keyword,
            "search_type": search_type,
            "total": 1,
            "results": [first],
            "detail": detail,
        }

    def _get_detail_with_api(self, item_id: str, first_result: Dict) -> Dict:
        """通过 getResource API 获取作品详情"""
        try:
            resp = self._session.post(
                f"{SEARCH_API_BASE}/cag2.ResourceService/getResource",
                json={"id": item_id},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json().get("data", {})
        except Exception as e:
            logger.error("getResource failed: %s", e)
            return {"title": first_result["title"], "formatted_text": first_result["title"]}

        suha = data.get("suha", {})
        desc = (suha.get("desc") or "").strip()
        tags = suha.get("tags", "")

        title = first_result.get("title", "")
        author = first_result.get("author", "")
        dynasty = first_result.get("dynasty", "")

        formatted_parts = []
        if title:
            formatted_parts.append(title)
        if dynasty or author:
            formatted_parts.append(f"{dynasty} {author}".strip())
        if desc:
            formatted_parts.append(desc)
        if tags:
            formatted_parts.append(f"标签: {tags}")

        formatted_text = "\n".join(formatted_parts)

        return {
            "title": title,
            "author": author,
            "dynasty": dynasty,
            "description": desc,
            "tags": tags,
            "url": first_result.get("url", ""),
            "formatted_text": formatted_text,
        }

    # ------------------------------------------------------------------
    # 格式化输出
    # ------------------------------------------------------------------

    def search_and_format(self, keyword: str, search_type: str = "SOURCE") -> str:
        result = self.search(keyword, search_type)
        return self.format_search_result(result, keyword)

    def search_detail_and_format(self, keyword: str, search_type: str = "ALL_SOURCE") -> str:
        result = self.search_detail(keyword, search_type)
        return self.format_detail_result(result, keyword)

    def format_search_result(self, result: Dict, keyword: str = None) -> str:
        keyword = keyword or result.get("keyword", "")
        if result.get("error"):
            return f"搜索出错: {result['error']}"

        if not result["results"]:
            return f"未找到与「{keyword}」相关的画作。"

        lines = [f"搜索关键词: {keyword}", f"共找到 {result['total']} 条结果:", ""]

        for i, item in enumerate(result["results"], 1):
            parts = [f"{i}. {item['title']}"]
            if item.get("dynasty"):
                parts.append(f"   朝代: {item['dynasty']}")
            if item.get("author"):
                parts.append(f"   作者: {item['author']}")
            if item.get("museum"):
                parts.append(f"   收藏: {item['museum']}")
            if item.get("url"):
                parts.append(f"   链接: {item['url']}")
            lines.append("\n".join(parts))

        return "\n\n".join(lines)

    def format_detail_result(self, result: Dict, keyword: str = None) -> str:
        keyword = keyword or result.get("keyword", "")
        if result.get("error"):
            return f"详情检索出错: {result['error']}"

        detail = result.get("detail") or {}
        formatted = detail.get("formatted_text", "").strip()
        if not formatted:
            return f"未找到与「{keyword}」相关的详情资料。"
        return formatted

    def close(self):
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def search_painting(keyword: str, search_type: str = "SOURCE") -> str:
    """便捷函数：搜索画作并返回文字结果"""
    with LtfcSearcher() as searcher:
        return searcher.search_detail_and_format(keyword, "ALL_SOURCE")
