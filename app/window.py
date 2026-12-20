"""小黑主窗口：数字人形象 + 字幕 + 对话交互。"""

from __future__ import annotations

import functools
import logging
import re
import threading
import time

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import llm
from .avatar import AvatarWidget
from .config import BARGE_LEVELS, AppConfig, save_config
from .dialogs import AgentConfigDialog, ModelConfigDialog
from .intent import IntentResult, match_intent
from .logging_setup import LOG_DIR
from .speech import AudioWorker, TTSWorker, is_quit_phrase, is_wake_phrase

log = logging.getLogger("xiaohei")


def _guard(func):
    """界面回调兜底：任何未预期异常都只记日志并提示，不让整个程序退出。"""

    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except Exception:
            log.exception("界面回调异常：%s", func.__name__)
            try:
                self._busy = False
                self.send_btn.setEnabled(True)
                self.status.setText("刚刚出了点小状况，再说一次就好")
                self.avatar.set_state("idle")
                self.audio.set_mode("wake")
            except Exception:
                pass
            return None

    return wrapper

APP_QSS = """
QWidget#Root { background: transparent; }
QLabel { color: #dbe7f7; }
QLabel#AppName { color: #f4f9ff; font-size: 15px; font-weight: 600; letter-spacing: 1px; }
QLabel#AppSub { color: #6f8098; font-size: 11px; }
QLabel#Status { color: #9fb3ca; font-size: 12px; }
QLabel#StatusPill {
    color: #8fe9ff; font-size: 11px; background: rgba(0, 180, 210, 0.12);
    border: 1px solid rgba(0, 200, 230, 0.28); border-radius: 11px; padding: 3px 12px;
}
QLabel#UserText { color: #6fe4ff; font-size: 12px; }
QLabel#ReplyText { color: #f4f9ff; font-size: 15px; line-height: 150%; }
QLabel#Hint { color: #5d6c82; font-size: 11px; }
QFrame#Subtitle {
    background: rgba(10, 16, 26, 0.86);
    border: 1px solid rgba(0, 210, 240, 0.22);
    border-radius: 18px;
}
QFrame#InputBar {
    background: rgba(10, 16, 26, 0.9);
    border: 1px solid rgba(0, 210, 240, 0.22);
    border-radius: 20px;
}
QLineEdit#ChatInput {
    background: transparent; border: none; color: #eaf3ff;
    font-size: 13px; padding: 4px 6px; selection-background-color: #1d6f86;
}
QLineEdit#ChatInput:focus { border: none; }
QPushButton#IconButton {
    background: rgba(22, 34, 52, 0.85); border: 1px solid rgba(90, 120, 160, 0.35);
    border-radius: 14px; color: #c9d9ee; font-size: 14px; padding: 0px;
}
QPushButton#IconButton:hover { background: rgba(32, 50, 74, 0.95); border-color: #00b8d4; color: #ffffff; }
QPushButton#SendButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #00c2e0, stop:1 #2f7dff);
    border: none; border-radius: 16px; color: #ffffff; font-size: 16px; font-weight: 600;
}
QPushButton#SendButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #29dcf5, stop:1 #4f93ff); }
QPushButton#SendButton:disabled { background: rgba(60, 78, 100, 0.7); color: #93a3b8; }
QMenu {
    background: #111a27; border: 1px solid #26364d; border-radius: 10px;
    color: #dbe7f7; padding: 6px; font-size: 13px;
}
QMenu::item { padding: 8px 22px; border-radius: 6px; }
QMenu::item:selected { background: #17394a; color: #ffffff; }
QMenu::separator { height: 1px; background: #223046; margin: 5px 10px; }
"""


def _ui_font(size: int, weight: int = 400) -> QFont:
    font = QFont("Microsoft YaHei UI", size)
    font.setWeight(QFont.Weight(weight))
    return font


class _NullAudio:
    def set_mode(self, mode: str) -> None:
        pass

    def set_barge_sensitivity(self, level: int) -> None:
        pass

    def current_mode(self) -> str:
        return "wake"

    def stop(self) -> None:
        pass

    def wait(self, timeout: int = 0) -> bool:
        return True


class _NullTTS:
    def enqueue(self, text: str) -> None:
        pass

    def stop_speaking(self) -> None:
        pass

    def start(self) -> None:
        pass

    def shutdown(self) -> None:
        pass


class XiaoHeiWindow(QWidget):
    llm_signal = pyqtSignal(str, str)
    greeting_signal = pyqtSignal()

    def __init__(self, cfg: AppConfig, parent=None, enable_audio: bool = True) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.enable_audio = enable_audio
        self.history = []
        self._busy = False
        self._listen_after_tts = False
        self._hide_after_tts = False
        self._awake = False
        self._tts_speaking = False
        self._tts_started_at = 0.0
        self._drag_origin = None
        self._fade = None
        self._type_timer = QTimer(self)
        self._type_timer.timeout.connect(self._type_tick)
        self._type_full = ""
        self._type_pos = 0

        self.setWindowTitle("小黑")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(478, 742)
        self.setStyleSheet(APP_QSS)

        self._build()
        self._init_audio()
        self.llm_signal.connect(self._on_llm_result)
        self.greeting_signal.connect(self._greet)
    # ------------------------------------------------------------- UI 构建
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 18)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        dot = QLabel("●")
        dot.setStyleSheet("color:#00e5ff;font-size:11px;")
        top.addWidget(dot)
        name_box = QVBoxLayout()
        name_box.setSpacing(0)
        self.app_name = QLabel("小黑 · XIAOHEI")
        self.app_name.setObjectName("AppName")
        self.app_name.setFont(_ui_font(12, 600))
        name_box.addWidget(self.app_name)
        self.app_sub = QLabel("数字人智能体")
        self.app_sub.setObjectName("AppSub")
        name_box.addWidget(self.app_sub)
        top.addLayout(name_box)
        top.addStretch(1)

        self.settings_btn = QPushButton("⋯")
        self.settings_btn.setObjectName("IconButton")
        self.settings_btn.setFixedSize(28, 28)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self._show_settings_menu)
        top.addWidget(self.settings_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("IconButton")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_to_tray)
        top.addWidget(self.close_btn)
        root.addLayout(top)

        self.avatar = AvatarWidget(self)
        self.avatar.clicked.connect(self._on_avatar_clicked)
        root.addWidget(self.avatar, 1)

        self.status = QLabel("轻唤「小黑小黑」，我马上就来")
        self.status.setObjectName("StatusPill")
        self.status.setFont(_ui_font(9))
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_row = QHBoxLayout()
        status_row.addStretch(1)
        status_row.addWidget(self.status)
        status_row.addStretch(1)
        root.addLayout(status_row)

        self.subtitle = QFrame()
        self.subtitle.setObjectName("Subtitle")
        sub_layout = QVBoxLayout(self.subtitle)
        sub_layout.setContentsMargins(18, 14, 18, 16)
        sub_layout.setSpacing(8)
        self.user_label = QLabel("想聊点什么？")
        self.user_label.setObjectName("UserText")
        self.user_label.setFont(_ui_font(9))
        self.user_label.setWordWrap(True)
        sub_layout.addWidget(self.user_label)
        self.reply_label = QLabel("我可以陪你聊天、答疑、出主意。语音或打字都可以。")
        self.reply_label.setObjectName("ReplyText")
        self.reply_label.setFont(_ui_font(11))
        self.reply_label.setWordWrap(True)
        self.reply_label.setMinimumHeight(72)
        self.reply_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        sub_layout.addWidget(self.reply_label, 1)
        root.addWidget(self.subtitle)

        input_bar = QFrame()
        input_bar.setObjectName("InputBar")
        input_layout = QHBoxLayout(input_bar)
        input_layout.setContentsMargins(8, 6, 8, 6)
        input_layout.setSpacing(6)
        self.input = QLineEdit()
        self.input.setObjectName("ChatInput")
        self.input.setPlaceholderText("也可以打字和我聊天…")
        self.input.setFont(_ui_font(10))
        self.input.returnPressed.connect(self._send_from_input)
        input_layout.addWidget(self.input, 1)
        self.mic_btn = QPushButton("🎙")
        self.mic_btn.setObjectName("IconButton")
        self.mic_btn.setFixedSize(30, 30)
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setToolTip("让我听你说")
        self.mic_btn.clicked.connect(self._on_avatar_clicked)
        input_layout.addWidget(self.mic_btn)
        self.send_btn = QPushButton("↑")
        self.send_btn.setObjectName("SendButton")
        self.send_btn.setFixedSize(32, 32)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._send_from_input)
        input_layout.addWidget(self.send_btn)
        root.addWidget(input_bar)

        self.hint = QLabel("右键任务栏的小黑图标 → 大模型配置 / 智能体配置")
        self.hint.setObjectName("Hint")
        self.hint.setFont(_ui_font(8))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.hint)

    # ------------------------------------------------------------- 音频
    def _init_audio(self) -> None:
        if not self.enable_audio:
            self.tts = _NullTTS()
            self.audio = _NullAudio()
            return
        self.tts = TTSWorker(self)
        self.tts.speak_started.connect(self._on_tts_started)
        self.tts.speak_finished.connect(self._on_tts_finished)
        self.tts.failed.connect(self._on_tts_failed)
        self.tts.start()

        self.audio = AudioWorker()
        self.audio.set_barge_sensitivity(self.cfg.barge_sensitivity)
        self.audio.wake_detected.connect(self._on_wake_signal)
        self.audio.utterance_ready.connect(self._on_utterance)
        self.audio.speech_detected.connect(self._on_barge_in)
        self.audio.listen_timeout.connect(self._on_listen_timeout)
        self.audio.level_changed.connect(self.avatar.set_level)
        self.audio.status.connect(self._on_audio_status)
        self.audio.failed.connect(self._on_audio_failed)
        self.audio.start()

    @_guard
    def _on_audio_status(self, text: str) -> None:
        if not self._awake:
            return
        if self.audio.current_mode() == "wake":
            self.status.setText(text)

    @_guard
    def _on_audio_failed(self, message: str) -> None:
        log.warning("语音功能不可用：%s", message)
        self.status.setText("语音不可用，打字也能聊")
        self.hint.setText(message)
        self.hint.setStyleSheet("color:#ff8a95;font-size:10px;")

    # ------------------------------------------------------------- 唤醒
    def animate_show(self) -> None:
        self._center_on_screen()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(220)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.start()

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(
            area.x() + (area.width() - self.width()) // 2,
            area.y() + (area.height() - self.height()) // 2,
        )

    def wake(self) -> None:
        """语音或任务栏触发：出现在屏幕中央并回应「我来了」。"""
        log.info("唤醒小黑")
        self._awake = True
        self._hide_after_tts = False
        self._listen_after_tts = False
        self._type_timer.stop()
        self.audio.set_mode("idle")
        self.tts.stop_speaking()
        self.history = []
        self.user_label.setText("")
        self.reply_label.setText("")
        self.input.clear()
        self.avatar.set_state("awake")
        self.status.setText("我来了，正在听你说…")
        self.animate_show()
        QTimer.singleShot(260, self._begin_greeting)

    def _begin_greeting(self) -> None:
        self.avatar.set_state("speaking")
        self.vtype("我来了，我在听～")
        self._listen_after_tts = True
        self.tts.enqueue("我来了")

    @_guard
    def _on_wake_signal(self) -> None:
        self.greeting_signal.emit()

    def _greet(self) -> None:
        self.wake()

    # ------------------------------------------------------------- 输入
    def _send_from_input(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        if self._busy:
            return
        self.input.clear()
        if not self._awake:
            self.wake()
            QTimer.singleShot(700, lambda: self._handle_user_text(text))
            return
        self._handle_user_text(text)

    def _on_avatar_clicked(self) -> None:
        if not self._awake:
            self.wake()
            return
        if self._busy:
            return
        self.tts.stop_speaking()
        self._listen_after_tts = False
        self.audio.set_mode("command")
        self.avatar.set_state("listening")
        self.status.setText("我在听，请说…")

    # ------------------------------------------------------------- 对话
    @_guard
    def _handle_user_text(self, text: str) -> None:
        log.info("用户输入：%s", text)
        if is_wake_phrase(text):
            self.wake()
            return
        if is_quit_phrase(text):
            self._goodbye()
            return
        if self._busy:
            return
        self.tts.stop_speaking()
        self._listen_after_tts = False
        self.audio.set_mode("idle")
        intent = match_intent(text, self.cfg)
        if intent is not None:
            self._reply_local(text, intent)
            return
        self._busy = True
        self.send_btn.setEnabled(False)
        self.status.setText("小黑正在想…")
        self.avatar.set_state("thinking")
        short = text if len(text) <= 60 else text[:60] + "…"
        self.user_label.setText("你说：" + short)
        self.reply_label.setText("……")
        self.history.append({"role": "user", "content": text})
        if len(self.history) > self.cfg.memory_turns * 2:
            self.history = self.history[-self.cfg.memory_turns * 2:]

        messages = [{"role": "system", "content": self.cfg.system_prompt()}]
        messages.extend(self.history)
        threading.Thread(target=self._llm_worker, args=(messages,), daemon=True).start()

    def _llm_worker(self, messages) -> None:
        try:
            reply = llm.chat(self.cfg, messages)
            self.llm_signal.emit("reply", reply)
        except llm.LLMError as exc:
            if str(exc) == "NO_KEY":
                self.llm_signal.emit("nokey", "")
            else:
                log.warning("大模型调用失败：%s", exc)
                self.llm_signal.emit("error", str(exc))
        except Exception as exc:  # pragma: no cover
            log.exception("大模型线程异常")
            self.llm_signal.emit("error", f"出了点小意外：{exc}")

    @_guard
    def _on_llm_result(self, kind: str, payload: str) -> None:
        log.info("大模型返回：%s，长度 %d", kind, len(payload or ""))
        if not self._awake:
            self._busy = False
            self.send_btn.setEnabled(True)
            return
        self._busy = False
        self.send_btn.setEnabled(True)
        if kind == "reply":
            self.history.append({"role": "assistant", "content": payload})
            self.vtype(self._clean_for_display(payload))
            self.status.setText("小黑正在说…")
            self.avatar.set_state("speaking")
            self._listen_after_tts = True
            self.tts.enqueue(self._clean_for_speech(payload))
        elif kind == "nokey":
            provider = self.cfg.provider()
            text = (
                f"我还差一把大模型的钥匙呢。右键任务栏里的小黑图标，"
                f"打开「大模型配置」，把 {provider.name} 的 API Key 填进去，我就能回答你啦。"
            )
            self.vtype(text)
            self.status.setText("请先配置大模型")
            self.avatar.set_state("idle")
            self._listen_after_tts = False
            self.tts.enqueue("我还差一把大模型的钥匙呢，请先在任务栏右键打开大模型配置。")
        else:
            self.vtype(payload)
            self.status.setText("出了点小状况")
            self.avatar.set_state("idle")
            self._listen_after_tts = True
            self.tts.enqueue(payload)

    def _reply_local(self, user_text: str, intent: IntentResult) -> None:
        """本地意图命中：不请求大模型，直接显示并朗读。"""
        short = user_text if len(user_text) <= 60 else user_text[:60] + "…"
        self.user_label.setText("你说：" + short)
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": intent.text})
        if len(self.history) > self.cfg.memory_turns * 2:
            self.history = self.history[-self.cfg.memory_turns * 2:]
        self.vtype(intent.text)
        self.status.setText("小黑正在说…")
        self.avatar.set_state("speaking")
        self._listen_after_tts = intent.action == "none"
        self.tts.enqueue(self._clean_for_speech(intent.text))
        if intent.action == "open_model":
            QTimer.singleShot(500, self.open_model_config)
        elif intent.action == "open_agent":
            QTimer.singleShot(500, self.open_agent_config)

    @_guard
    def _goodbye(self) -> None:
        log.info("进入休眠，收回托盘")
        self.tts.stop_speaking()
        self.audio.set_mode("wake")
        self.status.setText("好的，我在任务栏待命")
        self.avatar.set_state("speaking")
        self.vtype("好呀，我先休息一下。想我了就喊「小黑小黑」。")
        self._listen_after_tts = False
        self._hide_after_tts = True
        self.tts.enqueue("好呀，我先休息一下。想我了就喊小黑小黑。")

    @_guard
    def _on_utterance(self, text: str) -> None:
        self._handle_user_text(text)

    @_guard
    def _on_listen_timeout(self) -> None:
        if not self._awake:
            return
        self.audio.set_mode("wake")
        self.avatar.set_state("idle")
        self.status.setText("我在这儿，需要我时再喊「小黑小黑」")

    # ------------------------------------------------------------- TTS
    @_guard
    def _on_tts_started(self, text: str) -> None:
        self._tts_speaking = True
        self._tts_started_at = time.monotonic()
        if not self._awake:
            return
        self.avatar.set_state("speaking")
        self.status.setText("小黑正在说…")

    @_guard
    def _on_tts_finished(self) -> None:
        self._tts_speaking = False
        if self._hide_after_tts:
            self._hide_after_tts = False
            QTimer.singleShot(320, self.hide_to_tray)
            return
        if not self._awake:
            return
        if self._listen_after_tts:
            self._listen_after_tts = False
            self._start_listening()
        else:
            self.avatar.set_state("idle")

    @_guard
    def _on_tts_failed(self, message: str) -> None:
        self._tts_speaking = False
        log.error("语音合成异常：%s", message)
        self.hint.setText(message)
        self.hint.setStyleSheet("color:#ff8a95;font-size:10px;")
        if self._listen_after_tts:
            self._listen_after_tts = False
            self._start_listening()
        elif self._hide_after_tts:
            self._hide_after_tts = False
            self.hide_to_tray()

    def _on_barge_in(self) -> None:
        """朗读期间检测到用户持续说话：立刻闭嘴，转为倾听。"""
        if not self._awake or self._busy or not self._tts_speaking:
            return
        if time.monotonic() - self._tts_started_at < 0.8:
            return
        self._tts_speaking = False
        self.tts.stop_speaking()
        # 朗读线程收尾时还会发一次 speak_finished，这里保持 True 让它重新确认倾听态。
        self._listen_after_tts = True
        self._hide_after_tts = False
        self._start_listening()

    def _start_listening(self) -> None:
        if not self._awake:
            return
        self.audio.set_mode("command")
        self.avatar.set_state("listening")
        self.status.setText("我在听，请说…")

    def _clean_for_display(self, text: str) -> str:
        text = re.sub(r"[*_#`>]", "", text or "")
        text = re.sub(r"\n{2,}", "\n", text)
        return text.strip()

    def _clean_for_speech(self, text: str) -> str:
        text = re.sub(r"[*_#`>\[\]()]", "", text or "")
        text = text.replace("\n", "，")
        return re.sub(r"\s{2,}", " ", text).strip()

    # ------------------------------------------------------------- 字幕
    def vtype(self, text: str) -> None:
        self._type_timer.stop()
        self._type_full = text
        self._type_pos = 0
        self.reply_label.setText("")
        self._type_timer.start(24)

    @_guard
    def _type_tick(self) -> None:
        if self._type_pos >= len(self._type_full):
            self._type_timer.stop()
            return
        self._type_pos = min(len(self._type_full), self._type_pos + 3)
        self.reply_label.setText(self._type_full[: self._type_pos] + ("▍" if self._type_pos < len(self._type_full) else ""))

    # ------------------------------------------------------------- 配置
    def _fill_common_actions(self, menu: QMenu) -> None:
        menu.addAction("大模型配置", self.open_model_config)
        menu.addAction("智能体配置", self.open_agent_config)
        barge = menu.addMenu("打断灵敏度")
        for level in sorted(BARGE_LEVELS):
            label = BARGE_LEVELS[level][0]
            mark = "●" if level == self.cfg.barge_sensitivity else "　"
            action = barge.addAction(f"{mark} {label}")
            action.triggered.connect(
                lambda _checked=False, value=level: self.set_barge_sensitivity(value)
            )
        menu.addAction("打开日志目录", self.open_log_dir)

    def set_barge_sensitivity(self, level: int) -> None:
        self.cfg.barge_sensitivity = max(1, min(5, int(level)))
        try:
            self.audio.set_barge_sensitivity(self.cfg.barge_sensitivity)
        except Exception:
            pass
        save_config(self.cfg)
        log.info("打断灵敏度调整为 %s", self.cfg.barge_sensitivity)
        self.status.setText(f"打断灵敏度：{BARGE_LEVELS[self.cfg.barge_sensitivity][0]}")

    def open_log_dir(self) -> None:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR)))
            log.info("打开日志目录：%s", LOG_DIR)
        except Exception:
            log.exception("打开日志目录失败")
            self.hint.setText(f"日志位置：{LOG_DIR}")

    def _show_settings_menu(self) -> None:
        menu = QMenu(self)
        self._fill_common_actions(menu)
        menu.addSeparator()
        menu.addAction("隐藏小黑", self.hide_to_tray)
        menu.exec(self.settings_btn.mapToGlobal(QPoint(0, self.settings_btn.height() + 6)))

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("唤醒小黑", self.wake)
        menu.addSeparator()
        self._fill_common_actions(menu)
        menu.addSeparator()
        menu.addAction("隐藏小黑", self.hide_to_tray)
        menu.addAction("退出", lambda: QApplication.quit())
        menu.exec(event.globalPos())

    def open_model_config(self) -> None:
        self._show_for_settings()
        QTimer.singleShot(220, lambda: self._open_dialog("model"))

    def open_agent_config(self) -> None:
        self._show_for_settings()
        QTimer.singleShot(220, lambda: self._open_dialog("agent"))

    def _show_for_settings(self) -> None:
        self.tts.stop_speaking()
        if not self.isVisible():
            self.animate_show()
        if not self._awake:
            self._awake = True
        self.audio.set_mode("idle")
        self.avatar.set_state("idle")
        self.status.setText("配置好后，我就能更好地陪你聊天")

    def _open_dialog(self, kind: str) -> None:
        self.tts.stop_speaking()
        self.audio.set_mode("idle")
        if kind == "model":
            dialog = ModelConfigDialog(self.cfg, self)
        else:
            dialog = AgentConfigDialog(self.cfg, self)
        result = dialog.exec()
        self.refresh_identity()
        if self._awake:
            self.audio.set_mode("command")
            self.avatar.set_state("listening")
            self.status.setText("设置好了，我在听～")
        if result == QDialog.DialogCode.Accepted and self._awake:
            self.user_label.setText("")
            pinfo = self.cfg.provider()
            if kind == "model":
                self.vtype(f"已切换到大模型：{pinfo.name}（{pinfo.model}）。")
            else:
                self.vtype(f"人格已更新：{self.cfg.agent_preset()['name']}，我们继续聊吧。")

    def refresh_identity(self) -> None:
        self.app_name.setText(f"{self.cfg.nickname} · XIAOHEI")
        self.setWindowTitle(self.cfg.nickname)

    def preview_show(self) -> None:
        self._awake = True
        self.animate_show()
        self.user_label.setText("你说：今天有点累，陪我聊两句吧")
        self.reply_label.setText(
            "辛苦啦，先给自己倒杯温水，慢慢呼一口气。想聊聊今天发生了什么，"
            "还是听我讲个轻松的小故事？"
        )
        self.status.setText("我在听，请说…")
        self.avatar.set_state("speaking")

    # ------------------------------------------------------------- 显隐
    def hide_to_tray(self) -> None:
        self._awake = False
        self._listen_after_tts = False
        self._hide_after_tts = False
        self._type_timer.stop()
        self.tts.stop_speaking()
        self.audio.set_mode("wake")
        self.avatar.set_state("idle")
        if not self.isVisible():
            return
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(180)
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self.hide)
        self._fade.start()

    def shutdown(self) -> None:
        try:
            self.audio.stop()
            self.audio.wait(2000)
        except Exception:
            pass
        try:
            self.tts.shutdown()
        except Exception:
            pass

    # ------------------------------------------------------------- 拖动
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide_to_tray()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------- 背景
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 30, 30)
        painter.setClipPath(path)

        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(12, 18, 28, 242))
        grad.setColorAt(0.45, QColor(8, 12, 20, 238))
        grad.setColorAt(1.0, QColor(5, 8, 14, 246))
        painter.fillPath(path, grad)

        top_glow = QLinearGradient(0, 0, 0, 380)
        top_glow.setColorAt(0.0, QColor(0, 190, 225, 30))
        top_glow.setColorAt(1.0, QColor(0, 190, 225, 0))
        painter.fillPath(path, top_glow)

        pen = QPen(QColor(0, 205, 235, 70), 1.4)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()
