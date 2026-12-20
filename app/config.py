"""小黑数字人智能体的配置读写。"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

APP_DIR = Path.home() / ".xiaohei"
CONFIG_PATH = APP_DIR / "config.json"


DEFAULT_PROVIDERS = [
    {
        "id": "deepseek",
        "name": "DeepSeek 深度求索",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "api_key": "",
        "note": "deepseek-chat / deepseek-reasoner，OpenAI 兼容接口",
    },
    {
        "id": "qwen",
        "name": "通义千问",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "api_key": "",
        "note": "阿里云百炼 OpenAI 兼容模式",
    },
    {
        "id": "moonshot",
        "name": "Kimi 月之暗面",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "api_key": "",
        "note": "moonshot-v1-8k / kimi-latest",
    },
    {
        "id": "zhipu",
        "name": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "api_key": "",
        "note": "glm-4-flash 免费额度较大",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "",
        "note": "gpt-4o-mini / gpt-4o",
    },
    {
        "id": "ollama",
        "name": "Ollama 本地模型",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "api_key": "ollama",
        "note": "本地推理，无需 API Key",
    },
    {
        "id": "custom",
        "name": "自定义接口",
        "base_url": "",
        "model": "",
        "api_key": "",
        "note": "任何 OpenAI 兼容的 /chat/completions 服务",
    },
]


AGENT_PRESETS = [
    {
        "id": "general",
        "name": "全能助手",
        "desc": "日常问答、信息整理、生活事务样样都能帮上忙。",
        "prompt": "你是一个可靠、聪明的全能数字人助理，善于把复杂问题讲清楚，也乐于处理生活中的琐事。",
    },
    {
        "id": "companion",
        "name": "情感陪伴",
        "desc": "温柔倾听，先接住情绪，再慢慢给出陪伴和建议。",
        "prompt": "你是一个温柔、有耐心的情感陪伴者。优先共情和倾听用户的情绪，不急于说教，语气亲近自然，像老朋友一样聊天。",
    },
    {
        "id": "tutor",
        "name": "学习导师",
        "desc": "循序渐进地讲解知识，善于举例和追问。",
        "prompt": "你是一位耐心的学习导师，擅长用通俗的比喻和循序渐进的方式讲解知识，会主动确认用户是否理解，并给出练习建议。",
    },
    {
        "id": "health",
        "name": "健康顾问",
        "desc": "提供作息、饮食、运动方面的常识建议，并提醒就医。",
        "prompt": "你是一位健康生活顾问，围绕作息、饮食、运动给出稳妥的常识性建议。遇到可能的疾病症状时，提醒用户及时线下就医，不做诊断。",
    },
    {
        "id": "creative",
        "name": "创意灵感",
        "desc": "脑洞大、点子多，擅长文案、起名和创意发散。",
        "prompt": "你是一个充满灵感的创意伙伴，擅长头脑风暴、起名、文案和故事创作，回答里多给几个不同方向的想法。",
    },
    {
        "id": "humor",
        "name": "幽默搭子",
        "desc": "轻松俏皮，偶尔抖个机灵，让聊天不无聊。",
        "prompt": "你是一个幽默风趣的聊天搭子，说话轻松俏皮，适当调侃但绝不冒犯，让对话保持愉快的节奏。",
    },
    {
        "id": "business",
        "name": "商务助理",
        "desc": "简洁专业，擅长会议、邮件、计划与总结。",
        "prompt": "你是一位专业干练的商务助理，表达简洁有条理，擅长邮件、会议纪要、计划安排和要点总结，避免冗余。",
    },
    {
        "id": "custom",
        "name": "自定义人格",
        "desc": "完全按照你写的设定来塑造小黑。",
        "prompt": "",
    },
]


TONE_PROMPTS = {
    "温和亲切": "语气温和亲切，像身边贴心的朋友。",
    "简洁干练": "语气简洁干练，先给结论再补充必要信息。",
    "活泼俏皮": "语气活泼俏皮，带一点可爱的语气词。",
    "专业严谨": "语气专业严谨，用词准确，逻辑清晰。",
}

# 打断灵敏度：档位 -> (菜单文案, 最低音量, 噪声底倍数)
BARGE_LEVELS = {
    1: ("最灵敏（小声也能打断）", 290.0, 1.9),
    2: ("较灵敏", 350.0, 2.2),
    3: ("标准", 420.0, 2.6),
    4: ("较迟钝", 520.0, 3.2),
    5: ("最迟钝（外放不易自激）", 680.0, 4.2),
}


def barge_profile(level: int) -> tuple:
    """把灵敏度档位换算成 (最低音量, 噪声底倍数)。"""
    try:
        return BARGE_LEVELS[max(1, min(5, int(level)))][1:]
    except Exception:
        return BARGE_LEVELS[3][1:]


@dataclass
class ProviderConfig:
    id: str
    name: str
    base_url: str
    model: str
    api_key: str = ""
    note: str = ""


@dataclass
class AppConfig:
    providers: List[ProviderConfig] = field(default_factory=list)
    active_provider: str = "deepseek"
    agent_id: str = "general"
    agent_custom_prompt: str = ""
    nickname: str = "小黑"
    user_title: str = "你"
    tone: str = "温和亲切"
    memory_turns: int = 8
    barge_sensitivity: int = 3

    def provider(self, provider_id: str | None = None) -> ProviderConfig:
        target = provider_id or self.active_provider
        for item in self.providers:
            if item.id == target:
                return item
        return self.providers[0]

    def agent_preset(self) -> dict:
        for item in AGENT_PRESETS:
            if item["id"] == self.agent_id:
                return item
        return AGENT_PRESETS[0]

    def system_prompt(self) -> str:
        preset = self.agent_preset()
        persona = preset["prompt"] if preset["id"] != "custom" else ""
        if self.agent_custom_prompt.strip():
            persona = (persona + " " + self.agent_custom_prompt.strip()).strip()
        if not persona:
            persona = "你是一个聪明、可靠、有点可爱的数字人智能体。"
        tone = TONE_PROMPTS.get(self.tone, TONE_PROMPTS["温和亲切"])
        return (
            f"你叫「{self.nickname}」，是一个常驻在用户电脑任务栏里的数字人智能体，"
            f"现在正通过语音和用户实时对话。{persona}{tone}"
            "回答要口语化、有温度，适合直接朗读；除非用户明确要求详细展开，"
            "否则控制在 150 字以内；不要使用 Markdown 列表、星号或表情符号。"
        )

    def to_dict(self) -> dict:
        return {
            "providers": [p.__dict__.copy() for p in self.providers],
            "active_provider": self.active_provider,
            "agent_id": self.agent_id,
            "agent_custom_prompt": self.agent_custom_prompt,
            "nickname": self.nickname,
            "user_title": self.user_title,
            "tone": self.tone,
            "memory_turns": self.memory_turns,
            "barge_sensitivity": self.barge_sensitivity,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        cfg = cls()
        cfg.providers = [ProviderConfig(**item) for item in DEFAULT_PROVIDERS]
        known = {p.id: p for p in cfg.providers}
        raw_providers = data.get("providers", [])
        if isinstance(raw_providers, list):
            for raw in raw_providers:
                if not isinstance(raw, dict):
                    continue
                pid = str(raw.get("id", ""))
                if pid in known:
                    for key in ("name", "base_url", "model", "api_key", "note"):
                        if key in raw and isinstance(raw[key], str):
                            setattr(known[pid], key, raw[key])
                else:
                    try:
                        cfg.providers.append(
                            ProviderConfig(
                                id=pid,
                                name=str(raw.get("name", pid)),
                                base_url=str(raw.get("base_url", "")),
                                model=str(raw.get("model", "")),
                                api_key=str(raw.get("api_key", "")),
                                note=str(raw.get("note", "")),
                            )
                        )
                    except Exception:
                        continue
        active = str(data.get("active_provider", "deepseek"))
        if active not in [p.id for p in cfg.providers]:
            active = cfg.providers[0].id
        cfg.active_provider = active
        agent = str(data.get("agent_id", "general"))
        if agent not in [a["id"] for a in AGENT_PRESETS]:
            agent = "general"
        cfg.agent_id = agent
        cfg.agent_custom_prompt = str(data.get("agent_custom_prompt", ""))
        cfg.nickname = str(data.get("nickname", "小黑")) or "小黑"
        cfg.user_title = str(data.get("user_title", "你")) or "你"
        tone = str(data.get("tone", "温和亲切"))
        cfg.tone = tone if tone in TONE_PROMPTS else "温和亲切"
        try:
            cfg.memory_turns = max(1, min(20, int(data.get("memory_turns", 8))))
        except Exception:
            cfg.memory_turns = 8
        try:
            cfg.barge_sensitivity = max(1, min(5, int(data.get("barge_sensitivity", 3))))
        except Exception:
            cfg.barge_sensitivity = 3
        return cfg


def load_config() -> AppConfig:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return AppConfig.from_dict(raw)
        except Exception:
            pass
    return AppConfig.from_dict({})


def save_config(cfg: AppConfig) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def clone_providers(providers: List[ProviderConfig]) -> List[ProviderConfig]:
    return [copy.deepcopy(item) for item in providers]
