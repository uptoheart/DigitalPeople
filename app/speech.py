"""语音唤醒、语音识别与语音合成。"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from .config import barge_profile

SAMPLE_RATE = 16000
BLOCK_FRAMES = 1600  # 100ms

log = logging.getLogger("xiaohei")

WAKE_WORDS = ("小黑小黑", "小嘿小嘿", "小黑小嘿", "小嘿小黑", "你好小黑", "小黑你好")
WAKE_TOKENS = ("小黑", "小嘿", "晓黑")

QUIT_WORDS = ("退下", "退出", "再见", "拜拜", "关闭小黑", "休息吧", "先这样", "不聊了")
STRONG_QUIT_WORDS = ("关闭小黑", "退下", "休息吧", "不聊了", "先这样")

BARGE_MIN_SECONDS = 0.45  # 需要连续说话的时长
BARGE_COOLDOWN = 0.8  # 两次打断之间的最短间隔

CJK_SPACE = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")
PUNCT = re.compile(r"[\s，。！？、,.!?；;：:…~～\"'“”‘’]")


def _resource_root() -> Path:
    """源码运行取项目根目录；PyInstaller 打包后取解包目录。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", None)
        if base:
            return Path(base)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def default_model_path() -> Path:
    env = os.environ.get("XIAOHEI_VOSK_MODEL", "").strip()
    if env:
        return Path(env)
    return _resource_root() / "models" / "vosk-model-small-cn-0.22"


def clean_transcript(text: str) -> str:
    text = CJK_SPACE.sub("", text or "")
    return text.strip()


def is_wake_phrase(text: str) -> bool:
    norm = PUNCT.sub("", text or "")
    if not norm:
        return False
    for word in WAKE_WORDS:
        if word in norm:
            return True
    hits = sum(norm.count(token) for token in WAKE_TOKENS)
    return hits >= 2


def is_quit_phrase(text: str) -> bool:
    norm = PUNCT.sub("", text or "")
    if not norm:
        return False
    if any(word in norm for word in STRONG_QUIT_WORDS):
        return True
    return len(norm) <= 6 and any(word in norm for word in QUIT_WORDS)


class TTSWorker(QThread):
    """串行朗读队列，支持打断。"""

    speak_started = pyqtSignal(str)
    speak_finished = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()
        self._stopped = False
        self._interrupt = threading.Event()
        self._engine = None
        self._lock = threading.Lock()

    def enqueue(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self._interrupt.clear()
        self._queue.put(text)

    def stop_speaking(self) -> None:
        self._interrupt.set()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        with self._lock:
            engine = self._engine
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass

    def shutdown(self) -> None:
        self._stopped = True
        self._interrupt.set()
        self._queue.put(None)
        self.wait(3000)

    def _pick_voice(self, engine) -> None:
        try:
            voices = engine.getProperty("voices") or []
        except Exception:
            return
        preferred = None
        for voice in voices:
            label = (str(getattr(voice, "name", "")) + " " + str(getattr(voice, "id", ""))).lower()
            if "huihui" in label or "chinese" in label or "zh-cn" in label or "zh_cn" in label:
                preferred = voice
                break
        if preferred is not None:
            try:
                engine.setProperty("voice", preferred.id)
            except Exception:
                pass

    def run(self) -> None:
        try:
            import pyttsx3
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"语音合成组件不可用：{exc}")
            return
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", 178)
            engine.setProperty("volume", 1.0)
            self._pick_voice(engine)
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"语音合成初始化失败：{exc}")
            return
        with self._lock:
            self._engine = engine

        while not self._stopped:
            try:
                item = self._queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if item is None:
                break
            if self._interrupt.is_set():
                continue
            self.speak_started.emit(item)
            try:
                for chunk in self._split(item):
                    if self._interrupt.is_set():
                        break
                    engine.say(chunk)
                    engine.runAndWait()
            except Exception as exc:  # pragma: no cover
                log.warning("朗读失败：%s", exc)
                self.failed.emit(f"朗读失败：{exc}")
            self.speak_finished.emit()
        with self._lock:
            self._engine = None
        try:
            engine.stop()
        except Exception:
            pass

    @staticmethod
    def _split(text: str):
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) <= 70:
            yield text
            return
        pieces = re.split(r"(?<=[。！？!?；;\n])", text)
        buf = ""
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            if len(buf) + len(piece) <= 70:
                buf += piece
            else:
                if buf:
                    yield buf
                buf = piece
        if buf:
            yield buf


class AudioWorker(QThread):
    """后台音频线程：常驻监听唤醒词 + 按需采集一轮提问。"""

    wake_detected = pyqtSignal()
    utterance_ready = pyqtSignal(str)
    speech_detected = pyqtSignal()
    listen_timeout = pyqtSignal()
    level_changed = pyqtSignal(float)
    status = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, model_path: Optional[Path] = None, parent=None) -> None:
        super().__init__(parent)
        self.model_path = Path(model_path) if model_path else default_model_path()
        self._mode = "wake"
        self._mode_lock = threading.Lock()
        self._running = True
        self._last_wake = 0.0
        self._noise_floor = 180.0
        self._barge_start = 0.0
        self._last_barge = 0.0
        self._barge_rms, self._barge_ratio = barge_profile(3)

    def set_barge_sensitivity(self, level: int) -> None:
        self._barge_rms, self._barge_ratio = barge_profile(level)

    def set_mode(self, mode: str) -> None:
        with self._mode_lock:
            self._mode = mode

    def current_mode(self) -> str:
        with self._mode_lock:
            return self._mode

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        try:
            import sounddevice as sd
            import vosk
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"语音组件不可用：{exc}")
            return
        vosk.SetLogLevel(-1)
        if not self.model_path.exists():
            self.failed.emit("找不到语音识别模型，请检查 models 目录。")
            return
        self.status.emit("正在加载语音模型…")
        try:
            model = vosk.Model(str(self.model_path))
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"语音模型加载失败：{exc}")
            return
        self.status.emit("语音已就绪")

        try:
            stream = sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=BLOCK_FRAMES,
                dtype="int16",
                channels=1,
                latency="low",
            )
            stream.start()
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"麦克风打开失败：{exc}")
            return

        wake_rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
        noise_floor = self._noise_floor
        command_rec = None
        cmd_parts = []
        cmd_start = 0.0
        cmd_last_voice = 0.0
        cmd_speech_started = False
        cmd_silence = 0.0
        cmd_last_partial = ""
        warmup = 12
        try:
            while self._running:
                mode = self.current_mode()
                try:
                    data, _overflow = stream.read(BLOCK_FRAMES)
                except Exception as exc:  # pragma: no cover
                    if not self._running:
                        break
                    self.failed.emit(f"麦克风读取失败：{exc}")
                    break
                raw = bytes(data)
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
                rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0

                if mode == "idle":
                    # 空闲（含朗读期间）仍持续采集音量：用于口型动画与打断检测。
                    self.level_changed.emit(min(1.0, rms / 2600.0))
                    self._track_barge_in(rms)
                    continue

                if mode == "wake":
                    if warmup > 0:
                        noise_floor = 0.85 * noise_floor + 0.15 * rms
                        warmup -= 1
                    elif rms < noise_floor * 1.6:
                        noise_floor = 0.99 * noise_floor + 0.01 * rms
                    self._noise_floor = noise_floor
                    self.level_changed.emit(min(1.0, rms / 2600.0))
                    if wake_rec.AcceptWaveform(raw):
                        text = json.loads(wake_rec.Result()).get("text", "")
                        if self._check_wake(text):
                            self._handle_wake(wake_rec, model)
                            wake_rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
                    else:
                        partial = json.loads(wake_rec.PartialResult()).get("partial", "")
                        if self._check_wake(partial):
                            self._handle_wake(wake_rec, model)
                            wake_rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
                elif mode == "command":
                    if command_rec is None:
                        command_rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
                        cmd_parts = []
                        cmd_start = time.monotonic()
                        cmd_last_voice = cmd_start
                        cmd_speech_started = False
                        cmd_silence = 0.0
                        cmd_last_partial = ""
                    now = time.monotonic()
                    if command_rec.AcceptWaveform(raw):
                        piece = clean_transcript(
                            json.loads(command_rec.Result()).get("text", "")
                        )
                        if piece:
                            cmd_parts.append(piece)
                            cmd_speech_started = True
                            cmd_last_voice = now
                    else:
                        partial = clean_transcript(
                            json.loads(command_rec.PartialResult()).get("partial", "")
                        )
                        if partial and partial != cmd_last_partial:
                            cmd_last_partial = partial
                            cmd_speech_started = True
                            cmd_last_voice = now
                    threshold = max(180.0, noise_floor * 1.9)
                    if rms > threshold:
                        cmd_last_voice = now
                        cmd_speech_started = True
                        cmd_silence = 0.0
                    elif cmd_speech_started:
                        cmd_silence = now - cmd_last_voice
                    self.level_changed.emit(min(1.0, rms / 2600.0))

                    too_long = now - cmd_start > 20.0
                    ended = cmd_speech_started and cmd_silence > 0.85
                    if ended or too_long:
                        tail = clean_transcript(
                            json.loads(command_rec.FinalResult()).get("text", "")
                        )
                        if tail:
                            cmd_parts.append(tail)
                        text = "".join(cmd_parts)
                        command_rec = None
                        self.set_mode("idle")
                        self.level_changed.emit(0.0)
                        if text:
                            log.info("识别到提问：%s", text)
                            self.utterance_ready.emit(text)
                        else:
                            self.listen_timeout.emit()
                    elif not cmd_speech_started and now - cmd_start > 15.0:
                        command_rec = None
                        self.set_mode("idle")
                        self.level_changed.emit(0.0)
                        self.listen_timeout.emit()
        finally:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def _track_barge_in(self, rms: float) -> None:
        """空闲模式下检测持续说话，用于朗读期间的「打断」判断。"""
        now = time.monotonic()
        threshold = max(self._barge_rms, self._noise_floor * self._barge_ratio)
        if rms <= threshold:
            self._barge_start = 0.0
            return
        if self._barge_start <= 0.0:
            self._barge_start = now
            return
        if now - self._barge_start < BARGE_MIN_SECONDS:
            return
        self._barge_start = 0.0
        if now - self._last_barge < BARGE_COOLDOWN:
            return
        self._last_barge = now
        self.speech_detected.emit()

    def _check_wake(self, text: str) -> bool:
        if not text or not is_wake_phrase(text):
            return False
        now = time.monotonic()
        if now - self._last_wake < 1.2:
            return False
        self._last_wake = now
        return True

    def _handle_wake(self, wake_rec, model) -> None:
        log.info("检测到唤醒词")
        self.set_mode("idle")
        self.level_changed.emit(0.0)
        self.wake_detected.emit()
