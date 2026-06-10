"""
guess_number_core.py - 猜数字游戏核心逻辑
规则：4位不重复数字，玩家猜4位数字（可重复），反馈左起第一位=数字正确个数，左起第二位=位置也正确个数
"""
import random


def generate_secret():
    """生成4位不重复数字 (0-9)"""
    digits = list(range(10))
    random.shuffle(digits)
    return digits[:4]


def check_guess(secret, guess):
    """
    验证猜测结果
    secret: [int, int, int, int] - 4位不重复数字
    guess:  [int, int, int, int] - 玩家猜测的4位数字（可重复）

    Returns: (digit_correct, position_correct)
    左起第一位: 数字正确的个数 (value correct)
    左起第二位: 位置也正确的个数 (position correct)
    """
    if len(guess) != 4:
        raise ValueError("Guess must be exactly 4 digits")

    # 统计数字正确
    secret_counts = {}
    for d in secret:
        secret_counts[d] = secret_counts.get(d, 0) + 1

    guess_counts = {}
    for d in guess:
        guess_counts[d] = guess_counts.get(d, 0) + 1

    digit_correct = 0
    for d, cnt in guess_counts.items():
        if d in secret_counts:
            digit_correct += min(cnt, secret_counts[d])

    # 统计位置也正确
    position_correct = 0
    for i in range(4):
        if guess[i] == secret[i]:
            position_correct += 1

    return (digit_correct, position_correct)


def is_surprise(digit_correct, position_correct):
    """是否全部猜对"""
    return digit_correct == 4 and position_correct == 4


def guess_from_list(inputs):
    """将4个输入值转为整数列表，处理空值"""
    result = []
    for v in inputs:
        try:
            result.append(int(v))
        except (ValueError, TypeError):
            result.append(-1)
    return result


def validate_digit(value):
    """验证单个输入是否为0-9数字"""
    try:
        v = int(value)
        return 0 <= v <= 9
    except (ValueError, TypeError):
        return False


def format_hint(result):
    """格式化猜测结果提示"""
    digit_correct, position_correct = result
    if digit_correct == 4 and position_correct == 4:
        return '猜中了!'
    return f'{digit_correct}A{position_correct}B'


def validate_nickname(name):
    """验证昵称合法性
    Returns: (valid: bool, error_msg: str)
    规则: 中文不超过8个字符，英文不超过16个字符，不能只有空格
    """
    if not name or not name.strip():
        return False, '昵称不能为空'
    name = name.strip()
    # 检测是否包含中文字符
    cn_count = 0
    en_count = 0
    for ch in name:
        if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f':
            cn_count += 1
        else:
            en_count += 1
    if cn_count > 8:
        return False, '中文昵称不能超过8个字'
    if en_count > 16:
        return False, '英文昵称不能超过16个字符'
    return True, ''
