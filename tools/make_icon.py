"""用托盘图标渲染一个 exe 图标（打包前执行）。"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.tray import build_tray_icon  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    out_dir = os.path.join(ROOT, "build")
    os.makedirs(out_dir, exist_ok=True)
    pixmap = build_tray_icon(256).pixmap(256, 256)
    target = os.path.join(out_dir, "xiaohei.ico")
    if pixmap.isNull() or not pixmap.save(target):
        print("icon skipped")
        return 1
    print(target)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
