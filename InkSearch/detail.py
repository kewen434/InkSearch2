import requests
import sys
import json

# 真实可用的接口
url = "https://api.quanku.art/cag2.ResourceService/getResource"

# 必须带的请求头（缺一不可）
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://g2.ltfc.net/",
    "Origin": "https://g2.ltfc.net",
    "Content-Type": "application/json;charset=UTF-8",
}


def get_detail(item_id):
    """根据作品ID获取详情数据，返回 data dict 或 None。"""
    payload = {"id": item_id}
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
        return resp.json().get("data")
    except Exception as e:
        print(f"获取详情失败: {e}")
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        item_id = "6887252513d0be706598186c"
    else:
        item_id = sys.argv[1]

    data = get_detail(item_id)
    if data:
        print("请求成功！")
        print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])
    else:
        print("请求失败")
