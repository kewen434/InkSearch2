#!/usr/bin/env python3
"""
直接运行论文生成模式
"""

import os
import sys
import asyncio
from dotenv import load_dotenv

# 添加当前目录到 Python 路径
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# 加载环境变量
load_dotenv()

def run_paper_generation():
    """直接运行论文生成"""
    from main_ai_researcher import main_ai_researcher

    # 设置必要的参数
    category = os.getenv("CATEGORY", "vq")
    instance_id = os.getenv("INSTANCE_ID", "one_layer_vq")
    task_level = os.getenv("TASK_LEVEL", "task1")

    print(f"=== AI Researcher Paper Generation ===")
    print(f"Category: {category}")
    print(f"Instance ID: {instance_id}")
    print(f"Task Level: {task_level}")
    print("=" * 50)

    try:
        # 直接调用论文生成模式
        main_ai_researcher("", "", "Paper Generation Agent")
        print("=" * 50)
        print("Paper generation completed successfully!")
    except Exception as e:
        print(f"Error: {e}")
        raise

if __name__ == "__main__":
    run_paper_generation()