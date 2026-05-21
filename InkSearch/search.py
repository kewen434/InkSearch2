import requests
import sys
import csv
import json

# --------------------------
# 接口配置（你已验证可用）
# --------------------------
url = "https://api.quanku.art/cag2.AIRecommendation/searchOverview"
token = "ag6lAxV1HWdsVz0yZ5JOoKG.0ufpVv2gz6DS90uwWAo7wg=="
tourToken = "ag6lAxV1HWdsVz0yZ5JOoKG.0ufpVv2gz6DS90uwWAo7wg=="
cate = ["SHIYARTIST","HUIA","SHIY","PHOTO","ALBUM","ARTICAL"]


headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Content-Type": "application/json",
    "Referer": "https://g2.ltfc.net/",
    "Origin": "https://g2.ltfc.net"
}

# --------------------------
# 1. 请求接口数据
# --------------------------
def get_api_data(name):
    print("正在请求接口...")
    payload = {
        "page": {"skip": 0, "limit": 24},
        "keyword": name,
        # "ARTIST","SHIYARTIST","HUIA","SUFA","WENWU","SHIY","BOOK","WESTART","PHOTO","ALBUM","ARTICAL"
        "categories": cate,
        "filters": [],
        "token": token,
        "context": {
            "tourToken": tourToken,
            "appKey": "CAGWEB",
            "appSec": "ZETYK0B8KTQB41KYWA2",
            "tdid": "ag6dRhV1HWdsVPGG",
            "appVersion": ""
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        return response.json()
    except Exception as e:
        print(f"请求失败: {e}")
        return None

# --------------------------
# 2. 解析数据（适配 categoryList 结构）
# --------------------------
def parse_data(api_data,search_name):
    with open("json.dat", "w", encoding="utf-8") as f:
        json.dump(api_data, f, ensure_ascii=False, indent=2)
    results = []
    # 核心：数据在 categoryList 里，每个分类下的 data 包含藏品
    category_list = api_data.get("categoryList", [])

    for category in category_list:
        items = category.get("data", [])
        for item in items:
            # 处理不同类型的藏品
            if "huia" in item:
                work = item["huia"]
                name = work.get("name", "").strip()
                Id = work.get("Id","").strip()
                author = work.get("author", "").strip()
                dynasty = work.get("age", "").strip()
                museum = work.get("owner", "").strip()
                image_url = work.get("thumbTileUrl", "").strip()
                results.append({
                    "名称": name,
                    "编号": Id,
                    "作者": author,
                    "朝代": dynasty,
                    "收藏机构": museum,
                    "图片链接": image_url
                })
            elif "photo" in item:
                work = item["photo"]
                name = work.get("title", "").strip()
                Id = work.get("Id", "").strip()
                author = work.get("author", "").strip()
                dynasty = ""
                museum = ""
                image_url = work.get("snapUrl", "").strip()
            elif "book" in item:
                work = item["book"]
                name = work.get("title", "").strip()
                Id = work.get("Id", "").strip()
                author = work.get("author", "").strip()
                dynasty = ""
                museum = ""
                image_url = work.get("snapUrl", "").strip()
            elif "artical" in item:
                work = item["artical"]
                name = work.get("title", "").strip()
                Id = work.get("Id", "").strip()
                author = work.get("author", "").strip()
                dynasty = ""
                museum = ""
                image_url = work.get("coverPic", "").strip()
            else:
                continue

            results.append({
                "名称": name,
                "编号": Id,
                "作者": author,
                "朝代": dynasty,
                "收藏机构": museum,
                "图片链接": image_url
            })
    return results

# --------------------------
# 3. 导出为 CSV
# --------------------------
def export_to_csv(data, filename="藏品数据.csv"):
    if not data:
        print("没有数据可导出")
        return
    
    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["名称", "作者", "朝代", "收藏机构", "图片链接"])
        writer.writeheader()
        writer.writerows(data)
    print(f"\n✅ 数据已导出到: {filename}")

# --------------------------
# 主程序
# --------------------------
if __name__ == "__main__":
    if len(sys.argv) < 2:
        name="四禽图"
    else:
        name=sys.argv[1]
    api_data = get_api_data(name)
    if not api_data:
        exit(1)
    
    print("正在解析数据...")
    parsed_data = parse_data(api_data,name)
    
    print(f"\n📊 共解析到 {len(parsed_data)} 条数据：")
    for idx, item in enumerate(parsed_data, 1):
        print(f"{idx}. {item['名称']} | {item['编号']} | {item['作者']} | {item['图片链接']}")
    
    #print(parsed_data)