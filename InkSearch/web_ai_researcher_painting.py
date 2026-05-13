import os
import sys
import gradio as gr
import time
import json
import logging
import datetime
import requests
import base64
import inspect
from typing import Tuple, Dict, Any
import importlib
from dotenv import load_dotenv, set_key, find_dotenv, unset_key
import threading
import queue
import re
import random
import global_state

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")


def patch_starlette_template_response():
    """Bridge Gradio's older TemplateResponse call style to newer Starlette."""
    try:
        from starlette.templating import Jinja2Templates
    except Exception:
        return

    signature = inspect.signature(Jinja2Templates.TemplateResponse)
    parameters = list(signature.parameters)
    if len(parameters) < 3 or parameters[1] != "request":
        return

    original_template_response = Jinja2Templates.TemplateResponse

    def compat_template_response(self, *args, **kwargs):
        if (
            len(args) >= 2
            and isinstance(args[0], str)
            and isinstance(args[1], dict)
            and "request" in args[1]
        ):
            name = args[0]
            context = args[1]
            request = context["request"]
            remaining_args = args[2:]
            return original_template_response(
                self, request, name, context, *remaining_args, **kwargs
            )
        return original_template_response(self, *args, **kwargs)

    Jinja2Templates.TemplateResponse = compat_template_response


def patch_gradio_client_utils():
    """Fix gradio_client 1.3.0 bug: JSON schema 'additionalProperties' can be bool."""
    try:
        import gradio_client.utils as gcu
        original_fn = gcu._json_schema_to_python_type

        def patched_fn(schema, defs=None):
            if isinstance(schema, bool):
                return "bool"
            return original_fn(schema, defs)

        gcu._json_schema_to_python_type = patched_fn
    except Exception:
        pass

from main_ai_researcher import main_ai_researcher
from painting_analysis_agent import PaintingAnalysisAgent

# 日志设置
LOG_FILE = None
PAPER_FILE = None
PAPER_LOG = None

# 全局变量
painting_info = {
    "image_path": None,
    "image_base64": None,
    "painting_name": "",
    "description": "",
    "analysis_result": None
}

# 初始化古画分析agent
analysis_agent = PaintingAnalysisAgent()

def setup_logging():
    """设置日志系统"""
    logs_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(logs_dir, exist_ok=True)
    current_date = datetime.datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    log_file = os.path.join(logs_dir, f"painting_restorer_{current_date}.log")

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

    logging.info("Logging system initialized for painting restorer")
    return log_file

LOG_FILE = setup_logging()

def process_painting_image(image, painting_name, description):
    """处理古画图片信息"""
    global painting_info

    if image is not None:
        # 保存上传的图片
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        image_filename = f"ancient_painting_{timestamp}.png"
        image_path = os.path.join("uploads", image_filename)

        # 创建uploads目录
        os.makedirs("uploads", exist_ok=True)

        # 保存图片
        image.save(image_path)

        # 转换为base64
        with open(image_path, "rb") as image_file:
            painting_info["image_base64"] = base64.b64encode(image_file.read()).decode()

        painting_info["image_path"] = image_path
        painting_info["painting_name"] = painting_name if painting_name else "未命名古画"
        painting_info["description"] = description if description else ""

        logging.info(f"Painting image processed: {image_path}")

        b64 = painting_info["image_base64"]
        return f"""<div>
            <p><b>作品名称：</b>{painting_info['painting_name']}</p>
            <p><b>描述：</b>{painting_info['description'] or '无'}</p>
            <img src="data:image/png;base64,{b64}" style="max-width:100%;max-height:300px;border-radius:8px;" />
            <p style="color:green;">图片已上传，正在分析中...</p>
        </div>"""

    return "<p style='color:red;'>请先上传图片</p>"

def analyze_painting_with_agent():
    """使用agent分析古画"""
    global painting_info, analysis_agent

    if not painting_info["image_path"]:
        return "请先上传古画图片"

    try:
        # 调用古画分析agent
        analysis_result = analysis_agent.analyze_painting(
            painting_info["image_path"],
            painting_info["painting_name"],
            painting_info["description"]
        )

        painting_info["analysis_result"] = analysis_result

        # 生成详细分析报告
        report = generate_detailed_report(analysis_result)

        return report

    except Exception as e:
        logging.error(f"Error analyzing painting: {str(e)}")
        return f"分析失败: {str(e)}"

def generate_detailed_report(analysis_result: Dict[str, Any]) -> str:
    """生成详细的分析报告"""
    report = f"""
# 古画分析报告

## 📋 基本信息
- **作品名称**：{painting_info['painting_name']}
- **分析时间**：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
- **作品描述**：{painting_info['description'] if painting_info['description'] else '无'}

---

## 🎨 艺术风格与技法
{analysis_result.get('style_features', analysis_result.get('style', '暂无分析数据'))}

---

## 🏛️ 艺术流派与时代
- **艺术流派**：{analysis_result.get('art_school', analysis_result.get('school', '未知'))}
- **创作年代**：{analysis_result.get('era', '未知')}
- **作者推测**：{analysis_result.get('author_guess', analysis_result.get('author', '佚名'))}

---

## 📚 历史背景与文化内涵
{analysis_result.get('historical_context', analysis_result.get('background', '暂无详细历史背景'))}

---

## 🔍 损坏情况评估
{analysis_result.get('damage_assessment', '暂无损坏评估数据')}

---

## 🛠️ 修复建议
"""
    suggestions = analysis_result.get('repair_suggestions', analysis_result.get('suggestions', []))
    for i, suggestion in enumerate(suggestions, 1):
        report += f"{i}. {suggestion}\n"

    report += f"""

---

## 💎 文化艺术价值
{analysis_result.get('cultural_value', analysis_result.get('cultural_significance', '该作品具有重要的文化艺术价值'))}

---

## 🖼️ 相关作品参考
"""
    similar = analysis_result.get('similar_artworks', [])
    if similar:
        for i, artwork in enumerate(similar, 1):
            report += f"{i}. {artwork}\n"
    else:
        report += "暂无相关作品推荐"

    report += f"""

---
*报告由AI-Researcher古画分析系统自动生成*
"""

    return report

def retrieve_cultural_data(query: str):
    """从指定网站检索文物资料"""
    global analysis_agent

    try:
        # 使用agent检索历史资料
        results = analysis_agent.retrieve_historical_data(query)

        # 确保返回格式正确
        if "results" in results:
            return results["results"]
        else:
            return [{"error": "检索结果格式异常"}]

    except Exception as e:
        logging.error(f"Error retrieving data: {str(e)}")
        return [{"error": f"检索失败: {str(e)}"}]

def create_interface():
    """创建界面"""
    with gr.Blocks(theme=gr.themes.Soft(primary_hue="amber")) as app:

        # 标题
        gr.HTML("""
        <div style="display: flex; align-items: center; gap: 16px; margin-bottom: 20px;">
            <h1 style="margin: 0;">古画修复分析系统</h1>
        </div>
        """)

        with gr.Row():
            # 左侧：输入区域
            with gr.Column(scale=1):
                gr.Markdown("""
                ### 📷 上传古画图片
                """)

                # 图片上传组件
                image_upload = gr.Image(
                    label="上传古画图片",
                    type="pil",
                    elem_id="image_upload"
                )

                # 作品名称输入
                painting_name = gr.Textbox(
                    label="作品名称",
                    placeholder="请输入古画名称（可选）",
                    lines=1
                )

                # 描述输入
                description = gr.Textbox(
                    label="作品描述",
                    placeholder="请输入对古画的简单描述（可选）",
                    lines=3
                )

                # 处理按钮
                process_button = gr.Button(
                    "开始分析",
                    variant="primary",
                    size="lg"
                )

                # 预览区域
                preview_area = gr.HTML(
                    label="预览信息",
                    value="<p>请上传图片后点击分析</p>"
                )

                # 分析报告显示
                analysis_output = gr.Markdown(
                    label="分析报告",
                    value="暂无分析结果"
                )

            # 右侧：资料检索
            with gr.Column(scale=1):
                gr.Markdown("""
                ### 📚 文物资料检索
                """)

                # 检索关键词输入
                search_query = gr.Textbox(
                    label="检索关键词",
                    placeholder="输入关键词检索文物资料（如：山水画、明代、敦煌等）",
                    lines=2
                )

                # 检索按钮
                search_button = gr.Button(
                    "检索资料",
                    variant="secondary"
                )

                # 检索结果展示
                search_results = gr.JSON(
                    label="检索结果",
                    value=[]
                )

        # 底部：状态显示
        with gr.Row():
            status_output = gr.HTML(
                value="<span class='status-indicator status-success'></span> 就绪",
                label="状态"
            )

        # 样式
        gr.HTML("""
        <style>
        .status-indicator {
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 50%;
            margin-right: 8px;
        }
        .status-success {
            background-color: #4CAF50;
        }
        .status-error {
            background-color: #f44336;
        }
        </style>
        """)

        # 事件处理
        process_button.click(
            fn=process_painting_image,
            inputs=[image_upload, painting_name, description],
            outputs=[preview_area]
        ).then(
            fn=analyze_painting_with_agent,
            outputs=[analysis_output]
        )

        search_button.click(
            fn=retrieve_cultural_data,
            inputs=[search_query],
            outputs=[search_results]
        )

    return app

if __name__ == "__main__":
    patch_starlette_template_response()
    patch_gradio_client_utils()
    # 启动应用
    app = create_interface()
    app.launch(
        server_name="127.0.0.1",
        server_port=7861,
        share=False
    )
