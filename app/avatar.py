"""小黑数字人形象：用 QPainter 实时绘制的动态角色。"""

from __future__ import annotations

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

ACCENT = QColor(0, 229, 255)
ACCENT_SOFT = QColor(120, 245, 255)
VIOLET = QColor(139, 124, 255)
LISTEN_GREEN = QColor(64, 255, 170)
THINK_AMBER = QColor(255, 196, 92)


class AvatarWidget(QWidget):
    clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 360)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._phase = 0.0
        self._state = "idle"
        self._level = 0.0
        self._blink = 0.0
        self._next_blink = 2.6
        self._mouth = 0.0
        self._speaking = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        self._press_pos = None
        self._drag_target = None
        self._press_global = None

    # ---------------------------------------------------------------- state
    def set_state(self, state: str) -> None:
        if state not in ("idle", "listening", "thinking", "speaking", "awake"):
            state = "idle"
        self._state = state
        self._speaking = state == "speaking"
        self.update()

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))

    def _voice(self) -> float:
        """当前说话力度：优先取真实麦克风音量，无音频输入时用模拟值兜底。"""
        if self._level > 0.02:
            return self._level
        return 0.45 + 0.32 * math.sin(self._phase * 6.0)

    # ---------------------------------------------------------------- timer
    def _tick(self) -> None:
        self._phase += 0.05
        if self._blink > 0:
            self._blink -= 0.12
        else:
            self._next_blink -= 0.033
            if self._next_blink <= 0:
                self._blink = 1.0
                self._next_blink = random.uniform(2.4, 5.2)
        if self._speaking:
            speed = 0.16 + 0.62 * self._voice()
            self._mouth = (self._mouth + speed) % (math.pi * 2)
        else:
            self._mouth *= 0.85
        self.update()

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self._draw(painter)
        painter.end()

    def _draw(self, painter: QPainter) -> None:
        width = self.width()
        height = self.height()
        scale = min(width / 380.0, height / 400.0)
        breathe = 1.0 + 0.018 * math.sin(self._phase * 1.5)
        if self._state == "listening":
            breathe += 0.02 * math.sin(self._phase * 7.0) * (0.35 + self._level)
        bob = math.sin(self._phase * 1.15) * 6.0

        painter.save()
        painter.translate(width / 2.0, height / 2.0 + bob)
        painter.scale(scale * breathe, scale * breathe)

        accent = self._accent_color()
        self._draw_halo(painter, accent)
        self._draw_rings(painter, accent)
        self._draw_particles(painter, accent)
        self._draw_body(painter, accent)
        self._draw_ears(painter, accent)
        self._draw_head(painter, accent)
        self._draw_face(painter, accent)
        self._draw_antenna(painter, accent)
        if self._state == "thinking":
            self._draw_thinking(painter, accent)
        if self._state == "listening":
            self._draw_listening_hint(painter, accent)

        painter.restore()

    def _accent_color(self) -> QColor:
        if self._state == "listening":
            return LISTEN_GREEN
        if self._state == "thinking":
            return THINK_AMBER
        if self._state == "speaking":
            return QColor(90, 240, 255)
        return ACCENT

    def _draw_halo(self, painter: QPainter, accent: QColor) -> None:
        strength = 0.34 + 0.10 * math.sin(self._phase * 2.0)
        if self._state == "listening":
            strength += 0.18 * (0.3 + self._level)
        grad = QRadialGradient(QPointF(0, -10), 205)
        c1 = QColor(accent)
        c1.setAlphaF(min(0.55, strength))
        c2 = QColor(VIOLET)
        c2.setAlphaF(0.12)
        c3 = QColor(0, 0, 0, 0)
        grad.setColorAt(0.0, c1)
        grad.setColorAt(0.55, c2)
        grad.setColorAt(1.0, c3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(0, -10), 205, 205)

    def _draw_rings(self, painter: QPainter, accent: QColor) -> None:
        painter.save()
        painter.translate(0, -10)
        for index, radius in enumerate((146, 168)):
            color = QColor(accent)
            color.setAlphaF(0.30 if index == 0 else 0.16)
            pen = QPen(color, 2.2 if index == 0 else 1.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            start = int((self._phase * (26 + index * 16) + index * 140) * 16) % (360 * 16)
            span = int((130 - index * 40) * 16)
            painter.drawArc(QRectF(-radius, -radius, radius * 2, radius * 2), start, span)
            start2 = (start + 180 * 16) % (360 * 16)
            painter.drawArc(QRectF(-radius, -radius, radius * 2, radius * 2), start2, span // 2)
        painter.restore()

    def _draw_particles(self, painter: QPainter, accent: QColor) -> None:
        painter.save()
        painter.translate(0, -10)
        for i in range(7):
            angle = self._phase * (0.35 + i * 0.045) + i * (math.pi * 2 / 7)
            radius = 132 + 18 * math.sin(self._phase * 0.8 + i)
            x = math.cos(angle) * radius
            y = math.sin(angle) * radius * 0.92
            size = 2.0 + 2.6 * (0.5 + 0.5 * math.sin(self._phase * 2 + i * 1.7))
            color = QColor(accent)
            color.setAlphaF(0.30 + 0.35 * (0.5 + 0.5 * math.sin(self._phase * 1.6 + i)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), size, size)
        painter.restore()

    def _draw_body(self, painter: QPainter, accent: QColor) -> None:
        path = QPainterPath()
        path.moveTo(-92, 118)
        path.cubicTo(-96, 58, -62, 34, -40, 26)
        path.lineTo(40, 26)
        path.cubicTo(62, 34, 96, 58, 92, 118)
        path.cubicTo(60, 138, -60, 138, -92, 118)
        path.closeSubpath()
        grad = QLinearGradient(0, 20, 0, 140)
        grad.setColorAt(0.0, QColor(28, 36, 54))
        grad.setColorAt(1.0, QColor(8, 11, 18))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 90), 2))
        painter.setBrush(grad)
        painter.drawPath(path)

        collar = QPainterPath()
        collar.moveTo(-40, 30)
        collar.cubicTo(-18, 56, 18, 56, 40, 30)
        collar.cubicTo(18, 42, -18, 42, -40, 30)
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(accent)
        glow.setAlphaF(0.55)
        painter.setBrush(glow)
        painter.drawPath(collar)

        chest = QRadialGradient(QPointF(0, 82), 34)
        c = QColor(accent)
        c.setAlphaF(0.5 + 0.25 * math.sin(self._phase * 2.4))
        chest.setColorAt(0.0, c)
        chest.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(chest)
        painter.drawEllipse(QPointF(0, 82), 34, 22)

    def _draw_ears(self, painter: QPainter, accent: QColor) -> None:
        for side in (-1, 1):
            path = QPainterPath()
            path.moveTo(side * 40, -70)
            path.lineTo(side * 74, -128)
            path.lineTo(side * 82, -56)
            path.closeSubpath()
            grad = QLinearGradient(side * 40, -100, side * 80, -60)
            grad.setColorAt(0.0, QColor(24, 32, 48))
            grad.setColorAt(1.0, QColor(6, 8, 14))
            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 110), 2))
            painter.setBrush(grad)
            painter.drawPath(path)
            inner = QColor(accent)
            inner.setAlphaF(0.32 + 0.12 * math.sin(self._phase * 2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(inner)
            painter.drawEllipse(QPointF(side * 68, -98), 8, 14)

    def _draw_head(self, painter: QPainter, accent: QColor) -> None:
        grad = QLinearGradient(0, -92, 0, 84)
        grad.setColorAt(0.0, QColor(38, 50, 74))
        grad.setColorAt(0.55, QColor(16, 21, 32))
        grad.setColorAt(1.0, QColor(7, 9, 15))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 135), 2.4))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(0, -8), 88, 82)

        shine = QRadialGradient(QPointF(-32, -56), 60)
        shine.setColorAt(0.0, QColor(180, 240, 255, 42))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shine)
        painter.drawEllipse(QPointF(-26, -46), 56, 42)

    def _draw_face(self, painter: QPainter, accent: QColor) -> None:
        blink = 0.0
        if self._blink > 0:
            blink = math.sin(max(0.0, min(1.0, self._blink)) * math.pi)
        eye_h = 26 * (1.0 - 0.92 * blink)
        eye_w = 22.0
        if self._state == "listening":
            eye_h *= 1.06 + 0.06 * math.sin(self._phase * 6)
            eye_w *= 1.03

        for side in (-1, 1):
            cx = side * 34.0
            cy = -18.0
            glow = QRadialGradient(QPointF(cx, cy), 30)
            c = QColor(accent)
            c.setAlphaF(0.55)
            glow.setColorAt(0.0, c)
            glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(cx, cy), 30, 32)

            eye_grad = QLinearGradient(cx, cy - eye_h, cx, cy + eye_h)
            eye_grad.setColorAt(0.0, QColor(235, 255, 255))
            eye_grad.setColorAt(0.45, QColor(accent))
            eye_grad.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 170))
            painter.setBrush(eye_grad)
            painter.drawEllipse(QRectF(cx - eye_w / 2, cy - eye_h / 2, eye_w, eye_h))
            if blink < 0.5:
                painter.setBrush(QColor(255, 255, 255, 225))
                painter.drawEllipse(QPointF(cx - 4, cy - eye_h * 0.22), 4.2, 4.2)

        cheek = QColor(255, 106, 156, 62)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(cheek)
        painter.drawEllipse(QPointF(-55, 16), 13, 8)
        painter.drawEllipse(QPointF(55, 16), 13, 8)

        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 210), 3.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._speaking:
            voice = 0.22 + 0.78 * self._voice()
            open_amt = (0.30 + 0.70 * abs(math.sin(self._mouth))) * voice
            mouth_h = 4 + 20 * open_amt
            mouth_w = 27 - 9 * open_amt
            grad = QLinearGradient(0, 30, 0, 30 + mouth_h)
            grad.setColorAt(0.0, QColor(255, 150, 190, 235))
            grad.setColorAt(1.0, QColor(255, 84, 140, 210))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRoundedRect(
                QRectF(-mouth_w / 2, 28, mouth_w, mouth_h), mouth_w / 2, mouth_w / 2
            )
        else:
            path = QPainterPath()
            path.moveTo(-13, 28)
            path.quadTo(0, 36, 13, 28)
            painter.drawPath(path)

    def _draw_antenna(self, painter: QPainter, accent: QColor) -> None:
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 150), 2.4))
        painter.drawLine(QPointF(0, -92), QPointF(0, -112))
        pulse = 0.5 + 0.5 * math.sin(self._phase * 3.2)
        glow = QRadialGradient(QPointF(0, -116), 16)
        c = QColor(accent)
        c.setAlphaF(0.45 + 0.35 * pulse)
        glow.setColorAt(0.0, c)
        glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(0, -116), 16, 16)
        core = QColor(accent)
        core.setAlphaF(0.95)
        painter.setBrush(core)
        painter.drawEllipse(QPointF(0, -116), 4.2 + 1.4 * pulse, 4.2 + 1.4 * pulse)

    def _draw_thinking(self, painter: QPainter, accent: QColor) -> None:
        painter.save()
        painter.translate(0, -8)
        for i in range(3):
            angle = self._phase * 3.4 + i * (math.pi * 2 / 3)
            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 190), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0, 0), 116, 116)
            x = math.cos(angle) * 116
            y = math.sin(angle) * 116
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 220))
            painter.drawEllipse(QPointF(x, y), 3.6, 3.6)
        painter.restore()

    def _draw_listening_hint(self, painter: QPainter, accent: QColor) -> None:
        painter.save()
        painter.translate(0, 150)
        painter.setPen(Qt.PenStyle.NoPen)
        bars = 7
        for i in range(bars):
            level = 0.25 + 0.75 * abs(math.sin(self._phase * 4.2 + i * 0.7)) * (0.4 + self._level)
            h = 6 + 26 * level
            color = QColor(accent)
            color.setAlphaF(0.35 + 0.45 * level)
            painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(-bars * 5 + i * 10 - 3, -h / 2, 6, h), 3, 3
            )
        painter.restore()

    # ------------------------------------------------------------- dragging
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._drag_target = event.globalPosition().toPoint()
            self._press_global = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_target
            self._drag_target = event.globalPosition().toPoint()
            window = self.window()
            window.move(window.pos() + delta)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._press_pos is not None:
            moved = 0
            if self._press_global is not None:
                moved = (event.globalPosition().toPoint() - self._press_global).manhattanLength()
            self._press_pos = None
            self._press_global = None
            if moved < 6 and event.button() == Qt.MouseButton.LeftButton:
                self.clicked.emit()
        super().mouseReleaseEvent(event)
