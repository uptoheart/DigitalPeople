"""小黑 · 数字人智能体 启动入口。"""

from __future__ import annotations

import os
import sys
import time


def _prepare_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _run_preview() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    from app.config import load_config
    from app.window import XiaoHeiWindow

    app = QApplication(sys.argv)
    cfg = load_config()
    window = XiaoHeiWindow(cfg, enable_audio=False)
    window.preview_show()
    deadline = time.time() + 1.0
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview")
    os.makedirs(out_dir, exist_ok=True)
    states = [
        ("speaking", "小黑正在说…", "辛苦啦，先给自己倒杯温水，慢慢呼一口气。"),
        ("listening", "我在听，请说…", "我在听，你慢慢说，不着急。"),
        ("thinking", "小黑正在想…", "让我想一想，很快就有答案啦。"),
        ("idle", "我在这儿，需要我时再喊「小黑小黑」", "我在这儿，随时等你叫我。"),
    ]
    for state, status, reply in states:
        window.avatar.set_state(state)
        window.status.setText(status)
        window.reply_label.setText(reply)
        for _ in range(10):
            app.processEvents()
            time.sleep(0.02)
        window.grab().save(os.path.join(out_dir, f"preview_{state}.png"))
    print(os.path.join(out_dir, "preview_speaking.png"))
    window.shutdown()
    return 0


def _run_test_tts() -> int:
    import pyttsx3

    engine = pyttsx3.init()
    engine.setProperty("rate", 178)
    voices = engine.getProperty("voices") or []
    for voice in voices:
        label = (str(voice.name) + " " + str(voice.id)).lower()
        if "huihui" in label or "chinese" in label or "zh" in label:
            engine.setProperty("voice", voice.id)
            print("使用音色：", voice.name)
            break
    engine.say("你好，我是小黑，我来了。")
    engine.runAndWait()
    engine.stop()
    return 0


def _run_test_asr(seconds: int) -> int:
    import json

    import numpy as np
    import sounddevice as sd
    import vosk

    from app.speech import clean_transcript, default_model_path

    model_path = default_model_path()
    if not model_path.exists():
        print("模型缺失：", model_path)
        return 1
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(model_path))
    rec = vosk.KaldiRecognizer(model, 16000)
    print(f"请开始说话（{seconds} 秒）…")
    frames = []
    with sd.RawInputStream(
        samplerate=16000, blocksize=1600, dtype="int16", channels=1
    ) as stream:
        for _ in range(int(seconds * 10)):
            data, _ = stream.read(1600)
            rec.AcceptWaveform(bytes(data))
            frames.append(bytes(data))
    text = clean_transcript(json.loads(rec.FinalResult()).get("text", ""))
    peak = max(
        (float(np.abs(np.frombuffer(f, dtype=np.int16)).mean()) for f in frames),
        default=0.0,
    )
    print("识别结果：", text or "（没有识别到内容）")
    print("平均音量：", round(peak, 1))
    return 0


def _run_app() -> int:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtWidgets import QApplication

    from app.config import CONFIG_PATH, load_config
    from app.tray import TrayController
    from app.window import XiaoHeiWindow

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt_high_dpi_policy()
    )
    app = QApplication(sys.argv)
    app.setApplicationName("小黑")
    app.setApplicationDisplayName("小黑 · 数字人智能体")
    app.setQuitOnLastWindowClosed(False)

    cfg = load_config()
    window = XiaoHeiWindow(cfg)
    window.refresh_identity()
    tray = TrayController(window)
    tray.show()

    first_run = not CONFIG_PATH.exists()
    if first_run:
        QTimer.singleShot(1200, window.open_model_config)

    app.aboutToQuit.connect(window.shutdown)
    return app.exec()


def Qt_high_dpi_policy():
    from PyQt6.QtCore import Qt

    return Qt.HighDpiScaleFactorRoundingPolicy.PassThrough


def main() -> int:
    _prepare_console()
    from app.logging_setup import setup_logging

    log = setup_logging()
    try:
        return _dispatch()
    except SystemExit:
        raise
    except BaseException:
        log.exception("主流程异常退出")
        raise


def _dispatch() -> int:
    args = sys.argv[1:]
    if "--preview" in args:
        return _run_preview()
    if "--test-tts" in args:
        return _run_test_tts()
    if "--test-asr" in args:
        seconds = 5
        for index, arg in enumerate(args):
            if arg == "--test-asr" and index + 1 < len(args):
                try:
                    seconds = max(2, int(args[index + 1]))
                except ValueError:
                    pass
        return _run_test_asr(seconds)
    return _run_app()


if __name__ == "__main__":
    raise SystemExit(main())
