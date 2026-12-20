"""本地指令意图：命中规则就直接在本地回答，不消耗大模型额度、不等网络。"""

from __future__ import annotations

import datetime
import re
from typing import Optional

from .config import AppConfig

PUNCT = re.compile(r"[\s，。！？、,.!?；;：:…~～\"'“”‘’]")

HELP_WORDS = ("你能做什么", "能干什么", "会什么", "怎么用", "使用说明", "有什么功能", "帮助")
MODEL_WORDS = ("大模型配置", "打开模型配置", "配置大模型", "配置模型", "api配置")
AGENT_WORDS = ("智能体配置", "打开智能体", "配置人格", "角色配置", "设置人格")
NAME_WORDS = ("你叫什么", "你的名字", "你是谁", "你是叫什么")
TIME_WORDS = ("几点", "现在时间", "什么时间", "报时", "什么时候了")
DATE_WORDS = ("几号", "日期", "星期几", "周几", "今天是多少")

DIGITS = "零一二三四五六七八九"
WEEKDAYS = "一二三四五六日"


class IntentResult:
    """一条本地回答：text 直接朗读，action 是附带的一次性界面动作。"""

    def __init__(self, text: str, action: str = "none") -> None:
        self.text = text
        self.action = action


def _norm(text: str) -> str:
    return PUNCT.sub("", text or "")


def _cn_number(value: int) -> str:
    if value < 10:
        return DIGITS[value]
    if value < 20:
        tail = DIGITS[value % 10] if value % 10 else ""
        return "十" + tail
    tens, ones = divmod(value, 10)
    return DIGITS[tens] + "十" + (DIGITS[ones] if ones else "")


def _day_period(hour: int) -> str:
    if hour < 6:
        return "凌晨"
    if hour < 12:
        return "上午"
    if hour < 13:
        return "中午"
    if hour < 18:
        return "下午"
    return "晚上"


def _time_reply() -> str:
    now = datetime.datetime.now()
    hour = now.hour % 12 or 12
    return (
        f"现在是{_day_period(now.hour)}"
        f"{_cn_number(hour)}点{_cn_number(now.minute)}分。"
    )


def _date_reply() -> str:
    today = datetime.date.today()
    weekday = WEEKDAYS[today.weekday()]
    return (
        f"今天是{_cn_number(today.month)}月{_cn_number(today.day)}日，"
        f"星期{weekday}。"
    )


def _help_reply(cfg: AppConfig) -> str:
    return (
        f"我是{cfg.nickname}，会陪你聊天、答疑、出主意。"
        "喊「小黑小黑」或者点任务栏图标就能叫我，也可以直接打字，"
        "说「退下」我就回任务栏待命。"
    )


def _name_reply(cfg: AppConfig) -> str:
    return (
        f"我叫{cfg.nickname}，你的数字人助手。"
        "在任务栏右键的「智能体配置」里可以给我改名。"
    )


def _hit(norm: str, words) -> bool:
    return any(word in norm for word in words)


def match_intent(text: str, cfg: AppConfig) -> Optional[IntentResult]:
    """命中本地意图返回 IntentResult，否则返回 None 交给大模型。"""
    norm = _norm(text)
    if not norm or len(norm) > 24:
        return None

    if len(norm) <= 20 and _hit(norm, MODEL_WORDS):
        return IntentResult("好，这就打开大模型配置。", "open_model")
    if len(norm) <= 20 and _hit(norm, AGENT_WORDS):
        return IntentResult("好，这就打开智能体配置。", "open_agent")
    if len(norm) <= 16 and _hit(norm, HELP_WORDS):
        return IntentResult(_help_reply(cfg))
    if len(norm) <= 12 and _hit(norm, NAME_WORDS):
        return IntentResult(_name_reply(cfg))
    if len(norm) <= 16 and _hit(norm, TIME_WORDS):
        return IntentResult(_time_reply())
    if len(norm) <= 16 and _hit(norm, DATE_WORDS):
        return IntentResult(_date_reply())
    return None
