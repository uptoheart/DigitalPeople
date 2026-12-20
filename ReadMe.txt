小黑 · 数字人智能体（XiaoHei Digital People）
================================================

一个常驻 Windows 任务栏的桌面数字人：用 PyQt6 绘制会眨眼、会呼吸、会说话的卡通形象，
用 Vosk 做离线中文语音识别，用 pyttsx3 做语音朗读，用任意 OpenAI 兼容大模型（DeepSeek /
通义千问 / Kimi / 智谱 / OpenAI / Ollama 本地模型等）做对话大脑。

默认唤醒词：「小黑小黑」（也接受「小嘿小嘿」「你好小黑」等变体）。
默认退下词：「退下」「退出」「再见」「拜拜」「休息吧」「不聊了」等。


一、目录结构
------------

DigitalPeople/
├─ main.py                  启动入口（GUI 主程序 / 预览截图 / TTS 自测 / ASR 自测）
├─ requirements.txt         运行依赖清单
├─ xiahei.spec              PyInstaller 打包配置（含语音模型与依赖二进制）
├─ run.out / run.err        程序运行时的标准输出 / 错误输出
├─ app/                     业务代码
│  ├─ __init__.py           包说明与模块清单
│  ├─ config.py             配置读写（ProviderConfig / AppConfig / 预设人格 / 语气）
│  ├─ llm.py                OpenAI 兼容大模型客户端（chat / test_provider）
│  ├─ speech.py             语音：唤醒检测、语音识别线程、朗读线程
│  ├─ avatar.py             数字人形象：QPainter 实时绘制 + 帧动画
│  ├─ intent.py             本地指令意图：时间/日期/帮助/打开配置，走规则不调大模型
│  ├─ window.py             主窗口：形象、字幕、输入栏、状态机
│  ├─ dialogs.py            大模型配置 / 智能体配置对话框
│  ├─ logging_setup.py      文件日志、异常钩子、Qt 消息钩子、faulthandler
│  └─ tray.py               任务栏托盘图标与右键菜单
├─ models/                  语音资源
│  ├─ vosk-model-small-cn-0.22/   离线中文识别模型（Vosk 小模型）
│  ├─ vosk-model-small-cn-0.22.zip
│  └─ test_wake.wav         唤醒词测试音频
├─ tools/
│  └─ make_icon.py          用托盘图标渲染 build/xiaohei.ico（打包前执行）
├─ preview/                 --preview 模式下自动生成的四种状态截图
├─ build/                   PyInstaller 中间产物与图标
└─ dist/XiaoHei/            打包发行目录（XiaoHei.exe + _internal）


二、主要原理
------------

1. 交互状态机（window.py）
   idle（隐藏/待命） → wake（被唤醒、淡入屏幕中央） → speaking（朗读中）
        → listening（采集一轮提问） → thinking（请求大模型） → speaking …
   状态由三个来源驱动：
   - 语音线程：检测到唤醒词 → wake；一轮语音结束 → 用户提问；
   - 托盘/形象点击：左键托盘图标或点形象 → 唤醒 / 开始听；
   - 键盘输入：输入框回车同样走 _handle_user_text。

2. 语音链路（speech.py，全部在 QThread 里跑，不阻塞 UI）
   AudioWorker：
   - sounddevice 以 16kHz / 16bit / 单声道采集，每 100ms（1600 帧）一块；
   - 用 numpy 算 RMS 做音量与噪声底（noise_floor）自适应，用于静音判定与波形动画；
   - idle 模式也持续读取音频（只算音量、不识别），用于朗读期间检测「打断」；
     连续说话超过 0.45 秒且音量高于噪声底 2.6 倍即发 speech_detected，
     窗口收到后立刻停止朗读并转入倾听；
   - 「唤醒模式 wake」用 Vosk KaldiRecognizer 持续识别，命中唤醒词即发 wake_detected；
   - 「采集模式 command」新建识别器累积分片结果，靠「说话开始 + 0.85s 静音」或
     「最长 20s / 15s 无语音」收尾，拼成整句发 utterance_ready；
   - 每次唤醒有 1.2s 去抖间隔，避免重复触发。

   TTSWorker：
   - pyttsx3（Windows 上走 SAPI5）单线程串行朗读队列，自动挑选中文音色（huihui 等）；
   - 超过 70 字自动按标点切段；stop_speaking 可打断正在朗读/清空队列；
   - 通过 speak_started / speak_finished / failed 信号驱动窗口状态切换。

3. 大模型对话（llm.py + config.py）
   - 统一 OpenAI Chat Completions 协议：POST {base_url}/chat/completions，Bearer 鉴权；
   - 提示词 = 「身份 + 人格预设/自定义人设 + 语气风格 + 口语化/150 字以内/禁 Markdown」；
   - history 保留最近 memory_turns*2 条消息，作为多轮上下文；
   - 请求在独立线程中执行，结果通过 llm_signal 回主线程；
   - 401/402/403/404/429 等错误被翻译成中文友好提示；
   - 未配置 API Key 时返回 NO_KEY，界面引导用户打开「大模型配置」。

4. 数字人形象（avatar.py）
   - 全部用 QPainter 矢量绘制：光晕、旋转弧环、环绕粒子、身体、猫耳、头部、发光眼睛、
     嘴、天线；
   - 33ms（约 30fps）定时器推进相位 _phase：呼吸缩放、上下浮动、随机眨眼、
     说话时嘴巴开合（幅度跟随真实麦克风音量）、倾听时随音量抖动的声波条、思考时环绕光点；
   - 状态决定主题色：idle 青色、listening 绿色、thinking 琥珀色、speaking 亮青；
   - 支持鼠标拖拽移动整个窗口，短按（<6px）视为点击。

5. 界面与窗口（window.py）
   - 无边框 + 置顶 + Tool 窗口，透明背景，paintEvent 自绘圆角渐变玻璃卡片；
   - 顶部：名称/副标题 + 设置菜单 + 隐藏按钮；中部：数字人；下方：状态胶囊；
     字幕卡片（用户原话 + 打字机效果回复）；底部：输入框 + 麦克风 + 发送；
   - 显示/隐藏带淡入淡出动画，Esc 隐藏到托盘，关闭按钮也是隐藏而非退出；
   - 配置对话框继承 _TopMostDialog，保证不被置顶主窗口遮挡。

6. 配置持久化（config.py）
   - 位置：%USERPROFILE%\.xiaohei\config.json；
   - 原子写入（先写 .tmp 再 replace），读取失败自动回退默认值；
   - 内置 7 家大模型模板 + 8 种人格预设 + 4 种语气，未知配置项自动纠正。

7. 打包（xiahei.spec）
   - PyInstaller 收集 vosk / sounddevice / comtypes 的全部二进制与数据；
   - 显式 hiddenimports 保证 pyttsx3 SAPI5 驱动与 app 子模块被打进去；
   - 把 models/vosk-model-small-cn-0.22 一并复制到发行目录；
   - speech.py 的 _resource_root() 用 sys._MEIPASS 兼容源码运行与打包运行两种路径。


三、主要实现路径（关键调用流程）
--------------------------------

【启动】
main.py:main()
  → _run_app()
    → load_config()                      读取 ~/.xiaohei/config.json
    → XiaoHeiWindow(cfg)                 构建 UI
        → _build()                       搭建控件树
        → _init_audio()
            → TTSWorker.start()          朗读线程启动
            → AudioWorker.start()        麦克风常驻唤醒监听
    → TrayController(window).show()      托盘图标 + 首次出现气泡提示
    → 首次运行（无配置文件）1.2s 后自动弹出「大模型配置」
    → app.exec()                         进入 Qt 事件循环

【语音唤醒】
AudioWorker.run() 识别出唤醒词
  → _handle_wake() → wake_detected
  → window._on_wake_signal() → greeting_signal
  → window.wake()                    淡入居中、清空历史、状态=awake
  → _begin_greeting()                说「我来了」并设置 _listen_after_tts=True
  → TTSWorker 播完 → _on_tts_finished() → _start_listening()
  → audio.set_mode("command")        开始采集提问

【一轮问答】
utterance_ready(text) / 回车输入
  → window._handle_user_text(text)
      命中唤醒词 → wake()；命中退下词 → _goodbye()
      命中本地意图 match_intent() → _reply_local()（不走大模型，立即朗读）
      否则：_busy=True、avatar=thinking、history 追加 user
  → threading.Thread(_llm_worker)
      → llm.chat(cfg, messages)
      → llm_signal("reply", text) ──(Qt 信号跨线程)──> _on_llm_result()
  → _on_llm_result()
      history 追加 assistant
      vtype() 打字机显示（_clean_for_display）
      avatar=speaking，tts.enqueue(_clean_for_speech(text))
      _listen_after_tts=True
  → 朗读结束 → 自动回到 listening，等待下一句

【退下】
命中退下词 → _goodbye()
  说一句道别（_hide_after_tts=True），audio 回到 wake 模式
  → _on_tts_finished() → hide_to_tray() 淡出隐藏

【配置】
托盘右键 / 窗口 ⋯ 菜单 / 窗口右键菜单
  → ModelConfigDialog       编辑 providers，可「测试连接」，保存写回 config.json
  → AgentConfigDialog       选人格预设、昵称、称呼、语气、记忆轮数、补充人设
  → 保存后 refresh_identity() + cfg.system_prompt() 下一轮立即生效


四、使用指南
------------

1. 环境准备
   - Windows 10/11，Python 3.10+（打包产物需 64 位系统）；
   - 需可用的麦克风与扬声器；
   - 安装依赖：
         pip install -r requirements.txt
     （vosk 首次会下载 wheel，sounddevice 依赖系统 PortAudio，Windows 上已内置）

2. 语音模型
   - 确认 models/vosk-model-small-cn-0.22/ 已解压存在；
   - 若放在别处，可用环境变量指定：
         set XIAOHEI_VOSK_MODEL=D:\path\to\vosk-model-small-cn-0.22

3. 启动
   - 正常使用：   python main.py
   - 生成预览图： python main.py --preview      结果输出到 preview/*.png
   - 测试朗读：   python main.py --test-tts
   - 测试识别：   python main.py --test-asr 5     采集 5 秒并打印识别结果与音量

4. 首次配置大模型
   - 程序首次运行会自动弹出「大模型配置」；
   - 在左侧选择服务商，填写 API Key（Ollama 无需 Key），可点「测试连接」验证；
   - 勾选「启用此模型」后保存。也可随时通过托盘右键重新打开。
   - DeepSeek Key 申请：https://platform.deepseek.com

5. 日常使用
   - 唤醒：对着麦克风说「小黑小黑」，或左键单击任务栏托盘图标，或点主窗口形象；
   - 提问：唤醒后直接说话；也可以点麦克风按钮开始一轮录音；
   - 打字：在底部输入框输入后按回车；
   - 打断：小黑朗读时，你只要持续说半句以上（约 0.45 秒、音量明显高于环境噪声），
     它会立刻停下并转为倾听；说话时点形象/麦克风同样会立即停止朗读；
   - 本地指令：不用联网也不花额度就能回答 ——「现在几点」「今天几号」「星期几」
     「你能做什么」「你叫什么」「大模型配置」「智能体配置」；
   - 退下：说「退下 / 休息吧 / 不聊了」，或按 Esc / 点右上角 ✕ 隐藏到托盘；
   - 拖动：按住窗口任意空白处或形象可移动位置；
   - 右键：窗口内右键或托盘右键可打开「大模型配置 / 智能体配置 / 打断灵敏度 /
     打开日志目录 / 退出」；
   - 打断灵敏度：外放声音大、常被自己的声音打断，就调到「较迟钝 / 最迟钝」；
     说话小声打不断，就调到「较灵敏」；

6. 更换人格
   - 托盘右键 →「智能体配置」：选择全能助手 / 情感陪伴 / 学习导师 / 健康顾问 /
     创意灵感 / 幽默搭子 / 商务助理 / 自定义人格；
   - 可改昵称、「如何称呼你」、语气风格、对话记忆轮数，并追加补充人设；
   - 选择「自定义人格」时必须填写人设描述才能保存。

7. 配置文件
   - 路径：C:\Users\<用户名>\.xiaohei\config.json
   - 可手工编辑（如备份迁移），字段异常时程序会自动回退默认值；
   - 关键字段：active_provider / agent_id / tone / memory_turns /
     barge_sensitivity（1 最灵敏 … 5 最迟钝）；
   - 删除该文件即可恢复首次运行状态（会重新弹出配置向导）。

8. 日志
   - 位置：C:\Users\<用户名>\.xiaohei\logs\xiaohei.log（2MB × 2 轮转）
   - 未捕获异常、线程崩溃、Qt 警告、语音/大模型失败都会写进去；
   - 原生崩溃的线程栈另存于同目录 fault.log；
   - 托盘右键「打开日志目录」可直接跳转。

9. 打包发行
   - 先生成图标：   python tools/make_icon.py      → build/xiaohei.ico
   - 再执行打包：   pyinstaller xiahei.spec
   - 产物：dist/XiaoHei/XiaoHei.exe（含 _internal 与语音模型，可整目录拷贝分发）


五、常见问题
------------

- 提示「语音不可用，打字也能聊」：检查麦克风权限、设备占用、sounddevice 是否正常，
  以及模型目录是否存在；界面下方红色提示会给出具体原因。
- 提示「找不到语音识别模型」：确认 models/vosk-model-small-cn-0.22 已解压；
  或设置 XIAOHEI_VOSK_MODEL 指向模型目录。
- 提示「API Key 无效 / 余额不足 / 请求太频繁」：到「大模型配置」核对 Key 与模型名。
- 一直连不上：检查网络与 base_url；用 Ollama 时先确认本地服务已启动
  （默认 http://127.0.0.1:11434/v1）。
- 无法唤醒：先运行 python main.py --test-asr 5 看识别结果与音量，
  音量过低请在系统声音设置中调高麦克风输入。
- 打包后语音失效：确认 xiahei.spec 中的 models 数据项已随包复制，
  且 hiddenimports 包含 pyttsx3.drivers.sapi5。
