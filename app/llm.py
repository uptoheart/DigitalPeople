"""OpenAI 兼容大模型客户端。"""

from __future__ import annotations

import json
from typing import List, Dict

import requests

from .config import AppConfig, ProviderConfig


class LLMError(Exception):
    pass


def _friendly_http_error(status: int, body: str) -> str:
    body = (body or "").strip()
    if len(body) > 300:
        body = body[:300] + "..."
    if status == 401:
        return "API Key 无效或已过期（401），请到「大模型配置」检查密钥。"
    if status == 402:
        return "账户余额不足（402），请充值后再试。"
    if status == 403:
        return "没有访问权限（403），请确认密钥、模型名和账号权限。"
    if status == 404:
        return "接口地址或模型名不对（404），请检查配置。"
    if status == 429:
        return "请求太频繁或额度用尽（429），稍等一会儿再问我吧。"
    return f"大模型接口返回 {status}：{body}"


def _endpoint(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise LLMError("还没有填写接口地址。")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def chat(cfg: AppConfig, messages: List[Dict[str, str]], timeout: int = 90) -> str:
    provider = cfg.provider()
    if provider.id != "ollama" and not provider.api_key.strip():
        raise LLMError("NO_KEY")
    if not provider.model.strip():
        raise LLMError("还没有填写模型名称。")

    headers = {"Content-Type": "application/json"}
    if provider.api_key.strip():
        headers["Authorization"] = "Bearer " + provider.api_key.strip()

    payload = {
        "model": provider.model.strip(),
        "messages": messages,
        "temperature": 0.8,
        "stream": False,
    }
    try:
        resp = requests.post(
            _endpoint(provider.base_url),
            headers=headers,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=timeout,
        )
    except requests.exceptions.ConnectTimeout:
        raise LLMError("连接大模型超时，请检查网络或接口地址。")
    except requests.exceptions.ReadTimeout:
        raise LLMError("大模型思考太久了，稍后再问我一次吧。")
    except requests.exceptions.ConnectionError:
        raise LLMError("连不上大模型服务，请检查网络、接口地址，或本地模型是否已启动。")
    except Exception as exc:
        raise LLMError(f"请求失败：{exc}")

    if resp.status_code != 200:
        raise LLMError(_friendly_http_error(resp.status_code, resp.text))

    try:
        data = resp.json()
        choices = data.get("choices") or []
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            parts = []
            for piece in content:
                if isinstance(piece, dict) and piece.get("type") == "text":
                    parts.append(str(piece.get("text", "")))
            content = "".join(parts)
        text = (content or "").strip()
        if not text:
            reason = (choices[0].get("finish_reason") if choices else "") or ""
            if reason == "length":
                raise LLMError("回答太长了，被截断了，换个问法试试？")
            raise LLMError("大模型没有返回内容，请稍后再试。")
        return text
    except LLMError:
        raise
    except Exception:
        raise LLMError("大模型返回格式异常，请检查接口是否兼容 OpenAI 协议。")


def test_provider(provider: ProviderConfig, timeout: int = 30) -> str:
    if provider.id != "ollama" and not provider.api_key.strip():
        raise LLMError("API Key 为空。")
    headers = {"Content-Type": "application/json"}
    if provider.api_key.strip():
        headers["Authorization"] = "Bearer " + provider.api_key.strip()
    payload = {
        "model": provider.model.strip(),
        "messages": [{"role": "user", "content": "你好，请回复两个字：在线"}],
        "temperature": 0,
        "max_tokens": 16,
        "stream": False,
    }
    try:
        resp = requests.post(
            _endpoint(provider.base_url),
            headers=headers,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=timeout,
        )
    except Exception as exc:
        raise LLMError(f"连接失败：{exc}")
    if resp.status_code != 200:
        raise LLMError(_friendly_http_error(resp.status_code, resp.text))
    try:
        data = resp.json()
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    except Exception:
        raise LLMError("接口返回格式异常。")
    return str(content or "").strip() or "连接成功"
