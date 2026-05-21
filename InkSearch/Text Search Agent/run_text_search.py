import argparse
import asyncio
import json
import logging
import os
import sys
import datetime
from typing import List, Dict, Any, Union

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Support importing from "Text Search Agent" folder (name with spaces)
_this_dir = os.path.dirname(os.path.abspath(__file__))
if _this_dir not in sys.path:
    sys.path.insert(0, _this_dir)

from constant import COMPLETION_MODEL, LOG_PATH
from tools.ltfc_search import LtfcSearcher


logger = logging.getLogger(__name__)


def setup_logging(log_dir: str = None):
    """配置日志"""
    if log_dir is None:
        log_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(log_dir, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join(log_dir, f"text_search_{timestamp}.log")

    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    root_logger.setLevel(logging.INFO)

    file_handler = logging.FileHandler(log_file, encoding="utf-8", mode="a")
    file_handler.setLevel(logging.INFO)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    return log_file


def get_args():
    parser = argparse.ArgumentParser(description="Text Search Agent - 古画资料检索智能体")
    parser.add_argument("--keyword", type=str, required=True, help="搜索关键词（画作名称）")
    parser.add_argument("--search_type", type=str, default="SOURCE", help="搜索类型 (SOURCE/SUHA/SHIY/BOOK/ARTICLE)")
    parser.add_argument("--model", type=str, default=COMPLETION_MODEL, help="LLM 模型")
    parser.add_argument("--headless", type=str, default="true", help="是否使用无头浏览器 (true/false)")
    parser.add_argument("--log_dir", type=str, default=None, help="日志目录")
    return parser.parse_args()


class TextSearchFlow:
    """Text Search Agent 主流程

    参照 research_agent 的 FlowModule 模式设计。

    工作流程:
    1. 接收用户输入的画作名称
    2. 使用 LtfcSearcher 前往 g2.ltfc.net 检索
    3. 解析搜索结果
    4. 格式化并返回文字结果
    """

    def __init__(self, headless: bool = True, log_path: str = None, model: str = None):
        self.headless = headless
        self.log_path = log_path
        self.model = model or COMPLETION_MODEL
        self.searcher = LtfcSearcher()

    def run(self, keyword: str, search_type: str = "SOURCE") -> Dict[str, Any]:
        """执行搜索流程

        Args:
            keyword: 搜索关键词
            search_type: 搜索类型

        Returns:
            dict: 搜索结果
        """
        logger.info("Starting text search for: %s (type: %s)", keyword, search_type)

        # Step 1: 执行搜索
        search_result = self.searcher.search(keyword, search_type)

        logger.info("Search completed, found %d results", search_result.get("total", 0))

        # Step 2: 格式化输出
        formatted = self.searcher.format_search_result(search_result, keyword)

        return {
            "keyword": keyword,
            "search_type": search_type,
            "total": search_result.get("total", 0),
            "results": search_result.get("results", []),
            "formatted_text": formatted,
            "error": search_result.get("error"),
        }

    def close(self):
        self.searcher.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def main(args):
    """主函数

    Args:
        args: 命令行参数 (需包含 keyword, search_type, headless, log_dir)
    """
    log_file = setup_logging(args.log_dir)
    logger.info("Text Search Agent started, log file: %s", log_file)
    logger.info("Keyword: %s, Search type: %s", args.keyword, args.search_type)

    headless = args.headless.lower() in ("true", "1", "yes")

    with TextSearchFlow(headless=headless, log_path=log_file, model=args.model) as flow:
        result = flow.run(args.keyword, args.search_type)

    # 输出结果
    print("\n" + "=" * 60)
    print(result["formatted_text"])
    print("=" * 60)

    # 保存结果到 JSON
    output_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_file = os.path.join(output_dir, f"search_result_{timestamp}.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    logger.info("Results saved to: %s", output_file)

    return result


if __name__ == "__main__":
    args = get_args()
    main(args)
