import os
import sys
import json
import logging
import requests
import base64
from PIL import Image
import io
import datetime
from typing import Dict, Any, Optional
# OpenAI API 暂停使用。当前页面改为通过豆包 API 按画作名称补充检索信息。
# import openai
from dotenv import load_dotenv

load_dotenv()

class PaintingAnalysisAgent:
    """古画分析智能体"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.setup_openai()

    def setup_openai(self):
        """OpenAI API 已禁用，保留 mock 分析作为后备。"""
        self.api_key = ""
        self.client = None
        self.use_mock = True
        self.logger.info("OpenAI API disabled; using mock painting analysis")

        # OpenAI API 暂停使用：
        # self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        # if not self.api_key:
        #     self.logger.warning("No API key found, using mock analysis")
        #     self.use_mock = True
        # else:
        #     self.client = openai.OpenAI(api_key=self.api_key)
        #     self.use_mock = False

    def analyze_painting(self, image_path: str, painting_name: str, description: str) -> Dict[str, Any]:
        """
        分析古画

        Args:
            image_path: 图片路径
            painting_name: 作品名称
            description: 作品描述

        Returns:
            分析结果字典
        """
        try:
            # 读取图片并转换为base64
            with open(image_path, "rb") as image_file:
                image_base64 = base64.b64encode(image_file.read()).decode()

            if self.use_mock:
                return self.mock_analysis(painting_name, description)
            else:
                return self.gpt4v_analysis(image_base64, painting_name, description)

        except Exception as e:
            self.logger.error(f"Error analyzing painting: {str(e)}")
            return self.mock_analysis(painting_name, description)

    def gpt4v_analysis(self, image_base64: str, painting_name: str, description: str) -> Dict[str, Any]:
        """使用GPT-4V分析图片"""
        try:
            prompt = f"""
            你是一位专业的古画鉴定专家，请仔细分析这幅古画：

            作品名称：{painting_name}
            描述：{description}

            请从以下几个方面给出详细分析：
            1. 画风特征和技法（如笔法、墨法、设色等）
            2. 艺术流派和风格归属
            3. 可能的创作年代和作者推测
            4. 历史背景和文化内涵
            5. 画面损坏情况评估
            6. 修复建议和保存注意事项

            请以JSON格式返回分析结果，包含以下字段：
            - style_features: 画风特征
            - art_school: 艺术流派
            - era: 可能年代
            - author_guess: 作者推测
            - historical_context: 历史背景
            - damage_assessment: 损坏评估
            - repair_suggestions: 修复建议列表
            - cultural_value: 文化价值
            - similar_artworks: 相似作品推荐
            """

            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}}
                        ]
                    }
                ],
                max_tokens=1000
            )

            # 解析返回的JSON
            result_text = response.choices[0].message.content
            try:
                return json.loads(result_text)
            except json.JSONDecodeError:
                # 如果返回的不是JSON，则解析文本
                return self.parse_text_response(result_text)

        except Exception as e:
            self.logger.error(f"GPT-4V analysis failed: {str(e)}")
            return self.mock_analysis(painting_name, description)

    def mock_analysis(self, painting_name: str, description: str) -> Dict[str, Any]:
        """模拟分析结果（用于没有API key的情况）"""
        return {
            "style_features": "该画作采用传统中国画的笔墨技法，线条流畅，墨色层次丰富。画面构图讲究留白，体现了中国传统绘画的美学特征。",
            "art_school": "可能属于文人画流派，融合了院体画的技法特点。",
            "era": "清代（1644-1912）或民国时期（1912-1949）",
            "author_guess": "佚名，可能是当时的职业画家或文人画家",
            "historical_context": "该创作于社会变革时期，反映了传统绘画在现代化进程中的坚守与变化。",
            "damage_assessment": "画面整体保存较好，但存在以下问题：1）部分区域颜料轻微剥落；2）画心有轻微泛黄；3）装裱材料老化；4）可能有虫蛀痕迹。",
            "repair_suggestions": [
                "专业清洁：使用软毛刷和专用清洁剂清除画面表面污垢",
                "颜料修复：对剥落处进行补色，使用传统矿物颜料",
                "画心处理：脱酸处理，防止进一步泛黄",
                "重新装裱：更换新的装裱材料，使用酸中性纸",
                "环境控制：建议保存温度18-22℃，湿度50-60%",
                "定期检查：每年专业人员检查一次画作状况"
            ],
            "cultural_value": "该画作具有重要的艺术价值和历史价值，代表了中国传统绘画的一个发展阶段，对研究当时的绘画技法和审美观念具有重要意义。",
            "similar_artworks": [
                "1. 清代'四王'的山水画作品",
                "2. 民国时期的海派绘画",
                "3. 齐白石、张大千等近现代大师的早期作品"
            ]
        }

    def parse_text_response(self, text: str) -> Dict[str, Any]:
        """解析GPT返回的文本响应"""
        # 简单的文本解析逻辑
        result = {}
        lines = text.split('\n')

        current_key = None
        for line in lines:
            line = line.strip()
            if ':' in line and not line.startswith('-'):
                key, value = line.split(':', 1)
                key = key.strip().lower().replace(' ', '_')
                result[key] = value.strip()
            elif line.startswith('-') and current_key:
                if current_key not in result:
                    result[current_key] = []
                result[current_key].append(line[2:].strip())

        return result

    def retrieve_historical_data(self, query: str) -> Dict[str, Any]:
        """从数字文物库检索历史资料"""
        try:
            # 这里实现实际的网页检索功能
            # 现在使用模拟数据
            mock_data = {
                "query": query,
                "results": [
                    {
                        "source": "数字文物库",
                        "title": f"与'{query}'相关的古画作品",
                        "description": "这是一幅珍贵的古画作品，具有重要的艺术价值。",
                        "period": "明代",
                        "collection": "故宫博物院",
                        "url": "https://digicol.dpm.org.cn"
                    },
                    {
                        "source": "中国图像志索引典",
                        "title": f"与'{query}'相关的图像志资料",
                        "description": "该资料包含了详细的图像志分析。",
                        "category": "绘画",
                        "period": "清代",
                        "url": "https://chineseiconography.org"
                    }
                ]
            }
            return mock_data

        except Exception as e:
            self.logger.error(f"Error retrieving historical data: {str(e)}")
            return {"error": str(e)}

def main():
    """测试函数"""
    agent = PaintingAnalysisAgent()

    # 测试分析功能
    test_image = "test_painting.jpg"  # 替换为实际图片路径
    if os.path.exists(test_image):
        result = agent.analyze_painting(
            test_image,
            "测试古画",
            "这是一幅测试用的古画作品"
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("测试图片不存在")

if __name__ == "__main__":
    main()
