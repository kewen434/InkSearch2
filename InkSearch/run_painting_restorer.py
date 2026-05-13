#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
古画修复分析系统启动脚本
"""

import os
import sys
import logging
from datetime import datetime

# 添加当前目录到Python路径
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

def setup_environment():
    """设置环境变量"""
    # 设置环境变量
    os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

    # 创建必要的目录
    os.makedirs("uploads", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    os.makedirs("reports", exist_ok=True)

    print(f"环境设置完成 - {datetime.now()}")

def check_dependencies():
    """检查依赖项"""
    required_packages = [
        "gradio",
        "PIL",
        "requests",
        "openai",
        "python-dotenv"
    ]

    missing_packages = []

    for package in required_packages:
        try:
            __import__(package.replace("-", "_"))
        except ImportError:
            missing_packages.append(package)

    if missing_packages:
        print("缺少以下依赖项：")
        for package in missing_packages:
            print(f"  - {package}")
        print("\n请使用以下命令安装：")
        print(f"pip install {' '.join(missing_packages)}")
        return False

    return True

def main():
    """主函数"""
    print("=" * 50)
    print("古画修复分析系统")
    print("=" * 50)
    print()

    # 设置环境
    setup_environment()

    # 检查依赖
    if not check_dependencies():
        sys.exit(1)

    try:
        # 导入并启动Web界面
        from web_ai_researcher_painting import app

        print("正在启动Web界面...")
        print("访问地址：http://localhost:7861")
        print("按 Ctrl+C 停止服务器")
        print()

        # 启动应用
        app.launch(
            server_name="0.0.0.0",
            server_port=7861,
            share=False,
            quiet=False
        )

    except KeyboardInterrupt:
        print("\n正在停止服务器...")
        sys.exit(0)
    except Exception as e:
        print(f"启动失败：{str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()