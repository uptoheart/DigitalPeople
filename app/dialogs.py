"""大模型配置 / 智能体配置 对话框。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import llm
from .config import (
    AGENT_PRESETS,
    TONE_PROMPTS,
    AppConfig,
    clone_providers,
    save_config,
)

DIALOG_QSS = """
QDialog { background: #0d1119; }
QLabel { color: #c7d4e6; font-size: 13px; }
QLabel#Title { color: #f2f7ff; font-size: 20px; font-weight: 600; }
QLabel#Sub { color: #7d8da6; font-size: 12px; }
QLabel#Section { color: #00e5ff; font-size: 13px; font-weight: 600; }
QListWidget {
    background: #121824; border: 1px solid #223046; border-radius: 12px;
    color: #c7d4e6; font-size: 13px; padding: 6px; outline: none;
}
QListWidget::item { padding: 10px 12px; border-radius: 8px; margin: 2px; }
QListWidget::item:selected { background: #17394a; color: #eafcff; }
QListWidget::item:hover { background: #16202f; }
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background: #121824; border: 1px solid #26364d; border-radius: 8px;
    color: #eaf2ff; padding: 7px 10px; font-size: 13px; selection-background-color: #1d6f86;
}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #00b8d4; }
QComboBox QAbstractItemView {
    background: #121824; color: #eaf2ff; selection-background-color: #17394a;
    border: 1px solid #26364d;
}
QPushButton {
    background: #16202f; border: 1px solid #2a3b54; border-radius: 9px;
    color: #cfe0f5; padding: 8px 18px; font-size: 13px;
}
QPushButton:hover { background: #1c2a3d; border-color: #00b8d4; color: #ffffff; }
QPushButton#Primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00b8d4, stop:1 #2979ff);
    border: none; color: #ffffff; font-weight: 600;
}
QPushButton#Primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:1 #4f93ff); }
QCheckBox { color: #c7d4e6; font-size: 13px; spacing: 8px; }
QCheckBox::indicator {
    width: 17px; height: 17px; border-radius: 5px;
    border: 1px solid #2a3b54; background: #121824;
}
QCheckBox::indicator:checked { background: #00b8d4; border: 1px solid #00b8d4; }
QFrame#Card { background: #101725; border: 1px solid #1f2c40; border-radius: 14px; }
QFrame#Divider { background: #1f2c40; max-height: 1px; min-height: 1px; }
"""


class _TopMostDialog(QDialog):
    """配置窗口始终置顶，避免被无边框置顶的主窗口遮住。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.raise_()
        self.activateWindow()


class _TestWorker(QThread):
    done = pyqtSignal(bool, str)

    def __init__(self, provider, parent=None) -> None:
        super().__init__(parent)
        self.provider = provider

    def run(self) -> None:
        try:
            text = llm.test_provider(self.provider)
            self.done.emit(True, f"连接成功：{text}")
        except Exception as exc:
            self.done.emit(False, str(exc))


class ModelConfigDialog(_TopMostDialog):
    """配置 DeepSeek 等 OpenAI 兼容大模型，同一时间只有一个生效。"""

    def __init__(self, cfg: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.providers = clone_providers(cfg.providers)
        self.active_id = cfg.active_provider
        self._current = -1
        self._tester = None

        self.setWindowTitle("大模型配置")
        self.setStyleSheet(DIALOG_QSS)
        self.setMinimumSize(820, 540)
        self._build()
        self._fill_list()
        self._select(0, force=True)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        title = QLabel("大模型配置")
        title.setObjectName("Title")
        root.addWidget(title)
        sub = QLabel("选择一个大模型并填写密钥。小黑同一时间只会调用「生效」的那一个。")
        sub.setObjectName("Sub")
        root.addWidget(sub)

        body = QHBoxLayout()
        body.setSpacing(16)

        self.list = QListWidget()
        self.list.setFixedWidth(260)
        self.list.currentRowChanged.connect(self._on_row_changed)
        body.addWidget(self.list)

        card = QFrame()
        card.setObjectName("Card")
        right = QVBoxLayout(card)
        right.setContentsMargins(20, 18, 20, 18)
        right.setSpacing(12)

        self.name_label = QLabel("")
        self.name_label.setObjectName("Section")
        right.addWidget(self.name_label)

        self.note_label = QLabel("")
        self.note_label.setObjectName("Sub")
        self.note_label.setWordWrap(True)
        right.addWidget(self.note_label)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("https://api.deepseek.com/v1")
        form.addRow("接口地址", self.base_edit)

        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("deepseek-chat")
        form.addRow("模型名称", self.model_edit)

        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(8)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("sk-...")
        self.show_key = QCheckBox("显示")
        self.show_key.toggled.connect(
            lambda checked: self.key_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        key_layout.addWidget(self.key_edit, 1)
        key_layout.addWidget(self.show_key)
        form.addRow("API Key", key_row)

        right.addLayout(form)

        self.active_box = QCheckBox("启用此模型（同时只有一个生效）")
        self.active_box.toggled.connect(self._on_active_toggled)
        right.addWidget(self.active_box)

        self.result_label = QLabel("")
        self.result_label.setObjectName("Sub")
        self.result_label.setWordWrap(True)
        right.addWidget(self.result_label)

        right.addStretch(1)

        test_row = QHBoxLayout()
        test_row.addStretch(1)
        self.test_button = QPushButton("测试连接")
        self.test_button.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_button)
        right.addLayout(test_row)

        body.addWidget(card, 1)
        root.addLayout(body, 1)

        divider = QFrame()
        divider.setObjectName("Divider")
        root.addWidget(divider)

        footer = QHBoxLayout()
        hint = QLabel("提示：DeepSeek 可到 platform.deepseek.com 申请 API Key。")
        hint.setObjectName("Sub")
        footer.addWidget(hint)
        footer.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self.accept)
        footer.addWidget(save_btn)
        root.addLayout(footer)

    # ------------------------------------------------------------ helpers
    def _fill_list(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for index, provider in enumerate(self.providers):
            marker = "●" if provider.id == self.active_id else "○"
            item = QListWidgetItem(f"{marker}  {provider.name}")
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.list.addItem(item)
        self.list.blockSignals(False)

    def _select(self, row: int, force: bool = False) -> None:
        if row < 0 or row >= len(self.providers):
            return
        self.list.blockSignals(True)
        self.list.setCurrentRow(row)
        self.list.blockSignals(False)
        self._current = row
        self._load(row)

    def _load(self, row: int) -> None:
        provider = self.providers[row]
        self.name_label.setText(provider.name)
        self.note_label.setText(provider.note or "OpenAI 兼容接口")
        self.base_edit.setText(provider.base_url)
        self.model_edit.setText(provider.model)
        self.key_edit.setText(provider.api_key)
        self.active_box.blockSignals(True)
        self.active_box.setChecked(provider.id == self.active_id)
        self.active_box.blockSignals(False)
        self.result_label.setText("")
        self.result_label.setStyleSheet("color:#7d8da6;")

    def _store_current(self) -> None:
        if self._current < 0 or self._current >= len(self.providers):
            return
        provider = self.providers[self._current]
        provider.base_url = self.base_edit.text().strip()
        provider.model = self.model_edit.text().strip()
        provider.api_key = self.key_edit.text().strip()

    def _on_row_changed(self, row: int) -> None:
        if row < 0 or row == self._current:
            return
        self._store_current()
        self._current = row
        self._load(row)

    def _on_active_toggled(self, checked: bool) -> None:
        if self._current < 0:
            return
        provider = self.providers[self._current]
        if checked:
            self.active_id = provider.id
            self._fill_list()
            self.list.blockSignals(True)
            self.list.setCurrentRow(self._current)
            self.list.blockSignals(False)
            self.result_label.setStyleSheet("color:#64ffb4;")
            self.result_label.setText(f"{provider.name} 已设为当前生效的大模型。")
        else:
            if provider.id == self.active_id:
                self.active_box.blockSignals(True)
                self.active_box.setChecked(True)
                self.active_box.blockSignals(False)
                self.result_label.setStyleSheet("color:#ffc45c;")
                self.result_label.setText("至少需要保留一个大模型处于生效状态。")
            else:
                self.result_label.setText("")

    def _test_connection(self) -> None:
        self._store_current()
        provider = self.providers[self._current]
        if provider.id != "ollama" and not provider.api_key.strip():
            self.result_label.setStyleSheet("color:#ff8a95;")
            self.result_label.setText("请先填写 API Key。")
            return
        self.test_button.setEnabled(False)
        self.result_label.setStyleSheet("color:#7d8da6;")
        self.result_label.setText("正在连接…")
        self._tester = _TestWorker(provider, self)
        self._tester.done.connect(self._on_test_done)
        self._tester.start()

    def _on_test_done(self, ok: bool, message: str) -> None:
        self.test_button.setEnabled(True)
        self.result_label.setStyleSheet("color:#64ffb4;" if ok else "color:#ff8a95;")
        self.result_label.setText(message)

    def accept(self) -> None:  # noqa: D401
        self._store_current()
        if not any(p.id == self.active_id for p in self.providers):
            self.active_id = self.providers[0].id
        self.cfg.providers = self.providers
        self.cfg.active_provider = self.active_id
        save_config(self.cfg)
        super().accept()


class AgentConfigDialog(_TopMostDialog):
    """选择小黑的智能体倾向与人格设定。"""

    def __init__(self, cfg: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._current = -1

        self.setWindowTitle("智能体配置")
        self.setStyleSheet(DIALOG_QSS)
        self.setMinimumSize(820, 540)
        self._build()
        self._fill_list()
        self._select_index(
            next(
                (i for i, preset in enumerate(AGENT_PRESETS) if preset["id"] == cfg.agent_id),
                0,
            )
        )

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        title = QLabel("智能体配置")
        title.setObjectName("Title")
        root.addWidget(title)
        sub = QLabel("决定小黑更像哪一类伙伴：性格、专长与说话方式都会随之变化。")
        sub.setObjectName("Sub")
        root.addWidget(sub)

        body = QHBoxLayout()
        body.setSpacing(16)

        self.list = QListWidget()
        self.list.setFixedWidth(260)
        self.list.currentRowChanged.connect(self._on_row_changed)
        body.addWidget(self.list)

        card = QFrame()
        card.setObjectName("Card")
        right = QVBoxLayout(card)
        right.setContentsMargins(20, 18, 20, 18)
        right.setSpacing(12)

        self.name_label = QLabel("")
        self.name_label.setObjectName("Section")
        right.addWidget(self.name_label)

        self.desc_label = QLabel("")
        self.desc_label.setObjectName("Sub")
        self.desc_label.setWordWrap(True)
        right.addWidget(self.desc_label)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.nickname_edit = QLineEdit(self.cfg.nickname)
        self.nickname_edit.setMaxLength(12)
        form.addRow("智能体名称", self.nickname_edit)

        self.user_edit = QLineEdit(self.cfg.user_title)
        self.user_edit.setMaxLength(12)
        form.addRow("如何称呼你", self.user_edit)

        self.tone_combo = QComboBox()
        self.tone_combo.addItems(list(TONE_PROMPTS.keys()))
        if self.cfg.tone in TONE_PROMPTS:
            self.tone_combo.setCurrentText(self.cfg.tone)
        form.addRow("语气风格", self.tone_combo)

        self.memory_spin = QSpinBox()
        self.memory_spin.setRange(1, 20)
        self.memory_spin.setValue(self.cfg.memory_turns)
        self.memory_spin.setSuffix(" 轮")
        form.addRow("对话记忆", self.memory_spin)

        right.addLayout(form)

        prompt_label = QLabel("补充人设（可选）")
        prompt_label.setObjectName("Section")
        right.addWidget(prompt_label)
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setPlaceholderText(
            "例如：喜欢用温柔的比喻安慰人；回答前先叫我的名字；偶尔提到自己喜欢看星星……"
        )
        self.prompt_edit.setPlainText(self.cfg.agent_custom_prompt)
        self.prompt_edit.setMinimumHeight(110)
        right.addWidget(self.prompt_edit, 1)

        body.addWidget(card, 1)
        root.addLayout(body, 1)

        divider = QFrame()
        divider.setObjectName("Divider")
        root.addWidget(divider)

        footer = QHBoxLayout()
        hint = QLabel("保存后立即生效，下一次对话就会按新人格回答。")
        hint.setObjectName("Sub")
        footer.addWidget(hint)
        footer.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self.accept)
        footer.addWidget(save_btn)
        root.addLayout(footer)

    def _fill_list(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for index, preset in enumerate(AGENT_PRESETS):
            item = QListWidgetItem(f"{preset['name']}")
            item.setToolTip(preset["desc"])
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.list.addItem(item)
        self.list.blockSignals(False)

    def _select_index(self, index: int) -> None:
        if index < 0 or index >= len(AGENT_PRESETS):
            index = 0
        self.list.blockSignals(True)
        self.list.setCurrentRow(index)
        self.list.blockSignals(False)
        self._current = index
        self._load(index)

    def _load(self, index: int) -> None:
        preset = AGENT_PRESETS[index]
        self.name_label.setText(preset["name"])
        self.desc_label.setText(preset["desc"])
        if preset["id"] == "custom":
            self.prompt_edit.setPlaceholderText(
                "请写下你希望小黑成为的样子，例如：一位懂编程又爱讲冷笑话的伙伴……"
            )
        else:
            self.prompt_edit.setPlaceholderText(
                "可选：在所选倾向的基础上再补充一些专属设定……"
            )

    def _on_row_changed(self, row: int) -> None:
        if row < 0:
            return
        self._current = row
        self._load(row)

    def accept(self) -> None:  # noqa: D401
        index = self._current if self._current >= 0 else 0
        preset = AGENT_PRESETS[index]
        if preset["id"] == "custom" and not self.prompt_edit.toPlainText().strip():
            QMessageBox.warning(self, "还差一点设定", "选择「自定义人格」时，请写下小黑的人设描述。")
            return
        self.cfg.agent_id = preset["id"]
        self.cfg.agent_custom_prompt = self.prompt_edit.toPlainText().strip()
        self.cfg.nickname = self.nickname_edit.text().strip() or "小黑"
        self.cfg.user_title = self.user_edit.text().strip() or "你"
        self.cfg.tone = self.tone_combo.currentText()
        self.cfg.memory_turns = int(self.memory_spin.value())
        save_config(self.cfg)
        super().accept()
