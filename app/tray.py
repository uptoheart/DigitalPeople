"""任务栏托盘：左键唤醒小黑，右键打开配置菜单。"""

from __future__ import annotations

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .window import XiaoHeiWindow


def build_tray_icon(size: int = 64) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(3, 3, size - 6, size - 6)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor(18, 26, 40))
    grad.setColorAt(1.0, QColor(6, 9, 15))
    painter.setPen(QPen(QColor(0, 229, 255, 180), 2))
    painter.setBrush(grad)
    painter.drawRoundedRect(rect, 16, 16)

    scale = size / 64.0
    painter.translate(size / 2.0, size / 2.0 + 1.5 * scale)
    painter.scale(scale, scale)

    for side in (-1, 1):
        path = QPainterPath()
        path.moveTo(side * 13, -10)
        path.lineTo(side * 22, -26)
        path.lineTo(side * 25, -6)
        path.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(24, 33, 50))
        painter.drawPath(path)

    painter.setPen(QPen(QColor(0, 229, 255, 120), 1.6))
    painter.setBrush(QColor(13, 18, 28))
    painter.drawEllipse(QPointF(0, 0), 20, 18.5)

    glow = QColor(0, 229, 255, 90)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(QPointF(-7.5, -3), 7.5, 8)
    painter.drawEllipse(QPointF(7.5, -3), 7.5, 8)
    painter.setBrush(QColor(220, 255, 255))
    painter.drawEllipse(QPointF(-7.5, -3), 3.2, 3.8)
    painter.drawEllipse(QPointF(7.5, -3), 3.2, 3.8)

    painter.setPen(QPen(QColor(0, 229, 255, 200), 1.8))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(-5, 7)
    path.quadTo(0, 10.5, 5, 7)
    painter.drawPath(path)

    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    def __init__(self, window: XiaoHeiWindow, parent=None) -> None:
        super().__init__(parent)
        self.window = window
        self.tray = QSystemTrayIcon(build_tray_icon(), self)
        self.tray.setToolTip("小黑 · 数字人智能体（左键唤醒 / 右键菜单）")
        QApplication.instance().setWindowIcon(build_tray_icon(128))

        menu = QMenu()
        wake_action = menu.addAction("唤醒小黑")
        wake_action.triggered.connect(window.wake)
        menu.addSeparator()
        model_action = menu.addAction("大模型配置")
        model_action.triggered.connect(window.open_model_config)
        agent_action = menu.addAction("智能体配置")
        agent_action.triggered.connect(window.open_agent_config)
        log_action = menu.addAction("打开日志目录")
        log_action.triggered.connect(window.open_log_dir)
        menu.addSeparator()
        hide_action = menu.addAction("隐藏小黑")
        hide_action.triggered.connect(window.hide_to_tray)
        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(self.quit_app)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)

    def show(self) -> None:
        self.tray.show()
        self.tray.showMessage(
            "小黑已就位",
            "轻唤「小黑小黑」，或左键点击任务栏图标唤醒我。右键图标可以配置大模型与智能体。",
            QSystemTrayIcon.MessageIcon.Information,
            6000,
        )

    def _on_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.wake()

    def quit_app(self) -> None:
        self.window.shutdown()
        self.tray.hide()
        QApplication.quit()
