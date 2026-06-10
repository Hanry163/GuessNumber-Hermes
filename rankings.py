"""
rankings.py - 猜数字排行榜系统
v0.02: 支持昵称管理、段位系统、三维度排行榜
"""
import os
import json
import time
import re


# ── 配置文件路径 ──
RANKINGS_FILE = "rankings.json"

# ── 段位系统 ──
TITLES = [
    (0, 3,    "小道摸数"),
    (4, 10,   "灵童猜趣"),
    (11, 20,  "思灵小仙"),
    (21, 30,  "寻数客"),
    (31, 40,  "巧思仙使"),
    (41, 50,  "逸数散仙"),
    (51, 60,  "慧影仙卫"),
    (61, 70,  "御数行者"),
    (71, 80,  "天星猜仙"),
    (81, 90,  "云境仙魁"),
    (91, 100, "数界仙祖"),
    (101, 120, "数尊"),
    (121, 9999, "数神"),
]

# ── 昵称验证规则 ──
MAX_HANZI = 8
MAX_ENGLISH = 16


def validate_nickname(name: str) -> tuple:
    """
    验证昵称合法性
    返回: (is_valid: bool, error_msg: str)
    """
    name = name.strip()
    if not name:
        return False, "昵称不能为空"

    # 计算中英文长度
    hanzi_count = len(re.findall(r'[\u4e00-\u9fff]', name))
    english_chars = len(re.sub(r'[\u4e00-\u9fff\s\-_.0-9]', '', name))

    if hanzi_count > MAX_HANZI:
        return False, f"中文不能超过{MAX_HANZI}个汉字"
    if english_chars > MAX_ENGLISH:
        return False, f"英文不能超过{MAX_ENGLISH}个字符"

    # 允许的字符：中文、英文、数字、空格、-、_、.
    if not re.match(r'^[\u4e00-\u9fff\w\s\-.]+$', name):
        return False, "昵称只能包含中文、英文、数字、-_.和空格"

    return True, ""


def get_title(wins: int) -> str:
    """根据胜局数返回段位名"""
    for low, high, title in TITLES:
        if low <= wins <= high:
            return title
    return "小道摸数"


def get_title_index(wins: int) -> int:
    """返回段位序号（0起始）"""
    for i, (low, high, _) in enumerate(TITLES):
        if low <= wins <= high:
            return i
    return 0


def load_rankings() -> dict:
    """加载排行榜数据"""
    if not os.path.exists(RANKINGS_FILE):
        return {"players": {}}
    try:
        with open(RANKINGS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {"players": {}}


def save_rankings(data: dict):
    """保存排行榜数据"""
    with open(RANKINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_player(name: str) -> dict:
    """
    获取玩家数据。
    如果存在则返回历史记录，不存在则返回默认字段。
    返回: {"exists": bool, "data": {...}}
    """
    data = load_rankings()
    name = name.strip()
    if name in data["players"]:
        return {"exists": True, "data": data["players"][name]}
    return {
        "exists": False,
        "data": {
            "total_wins": 0,
            "total_guesses": 0,
            "total_time": 0.0,
            "best_game": None,
            "history": []
        }
    }


def record_game(name: str, guesses: int, time_cost: float):
    """
    记录一局游戏的成绩
    name: 玩家昵称
    guesses: 猜测次数
    time_cost: 用时（秒）
    """
    data = load_rankings()
    name = name.strip()

    if name not in data["players"]:
        data["players"][name] = {
            "total_wins": 0,
            "total_guesses": 0,
            "total_time": 0.0,
            "best_game": None,
            "history": []
        }

    player = data["players"][name]
    player["total_wins"] += 1
    player["total_guesses"] += guesses
    player["total_time"] += time_cost

    # 最佳成绩
    if (player["best_game"] is None or
            guesses < player["best_game"]["guesses"] or
            (guesses == player["best_game"]["guesses"] and
             time_cost < player["best_game"]["time"])):
        player["best_game"] = {
            "guesses": guesses,
            "time": round(time_cost, 1)
        }

    # 历史记录（保留最近50条）
    player["history"].append({
        "guesses": guesses,
        "time": round(time_cost, 1),
        "played_at": time.strftime("%Y-%m-%d %H:%M")
    })
    if len(player["history"]) > 50:
        player["history"] = player["history"][-50:]

    save_rankings(data)

    return {
        "total_wins": player["total_wins"],
        "title": get_title(player["total_wins"]),
        "best_game": player["best_game"]
    }


def get_rankings() -> dict:
    """
    生成三个排行榜
    返回: {
        "wins": [(排名, 昵称, 胜局数), ...],    # 胜局榜，降序
        "avg_guesses": [(排名, 昵称, 平均猜测次数), ...],  # 次数榜，升序
        "avg_time": [(排名, 昵称, 平均用时), ...]  # 用时榜，升序
    }
    """
    data = load_rankings()
    players = []

    for name, pdata in data["players"].items():
        if pdata["total_wins"] > 0:
            avg_g = round(pdata["total_guesses"] / pdata["total_wins"], 1)
            avg_t = round(pdata["total_time"] / pdata["total_wins"], 1)
            players.append({
                "name": name,
                "wins": pdata["total_wins"],
                "avg_guesses": avg_g,
                "avg_time": avg_t
            })

    # 胜局榜（降序）
    wins_sorted = sorted(players, key=lambda x: -x["wins"])

    # 次数榜（升序）
    avg_g_sorted = sorted(players, key=lambda x: x["avg_guesses"])

    # 用时榜（升序）
    avg_t_sorted = sorted(players, key=lambda x: x["avg_time"])

    def _with_rank(sorted_list):
        """给排序结果加排名"""
        result = []
        for i, p in enumerate(sorted_list, 1):
            result.append((i, p["name"], p))
        return result

    return {
        "wins": _with_rank(wins_sorted),
        "avg_guesses": _with_rank(avg_g_sorted),
        "avg_time": _with_rank(avg_t_sorted)
    }


def reset_rankings():
    """重置所有排行榜数据"""
    save_rankings({"players": {}})
