#!/usr/bin/env python3
"""
AI Researcher 系统启动脚本
"""

import os
import sys
import argparse
os.environ["PYTHONIOENCODING"] = "utf-8"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
from dotenv import load_dotenv

# 添加当前目录到 Python 路径
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# 加载环境变量
load_dotenv()

from main_ai_researcher import main_ai_researcher

def main():
    parser = argparse.ArgumentParser(description='AI Researcher System')
    parser.add_argument('--mode', type=str, required=True,
                        choices=['Detailed Idea Description', 'Reference-Based Ideation', 'Paper Generation Agent'],
                        help='运行模式')
    parser.add_argument('--input', type=str, default='',
                        help='输入内容（Detailed Idea Description 模式使用）')
    parser.add_argument('--reference', type=str, default='',
                        help='参考内容（Reference-Based Ideation 模式使用）')

    args = parser.parse_args()

    print(f"=== AI Researcher System ===")
    print(f"Mode: {args.mode}")
    print(f"Category: {os.getenv('CATEGORY')}")
    print(f"Instance ID: {os.getenv('INSTANCE_ID')}")
    print(f"Task Level: {os.getenv('TASK_LEVEL')}")
    print("=" * 50)

    # 调用主函数
    try:
        main_ai_researcher(args.input, args.reference, args.mode)
    except SystemExit as e:
        # Paper generation mode will exit with SystemExit, that's expected
        if args.mode == 'Paper Generation Agent':
            print("Paper generation process completed!")
        else:
            raise
    except Exception as e:
        print(f"Error occurred: {e}")
        raise

    print("=" * 50)
    print("System execution completed!")

if __name__ == "__main__":
    main()
