# -*- coding: utf-8 -*-
"""微信语音下载组件 —— 配置常量模块"""

APP_NAME = "微信语音下载组件"
APP_VERSION = "1.0.0"

# 支持的语音源文件后缀（微信 PC 端语音实际存储格式）
# 新版微信(3.x) 语音为 silk 编码，旧版为 amr
SOURCE_EXTENSIONS = (".silk", ".amr", ".aud", ".wav", ".mp3", ".m4a", ".mp4")

# 可转码输出的目标格式
OUTPUT_FORMATS = {
    "mp3": {
        "label": "MP3（通用，推荐）",
        "ext": ".mp3",
        "ffmpeg_args": ["-f", "mp3", "-ar", "16000", "-ac", "1", "-b:a", "64k"],
    },
    "wav": {
        "label": "WAV（无损）",
        "ext": ".wav",
        "ffmpeg_args": ["-f", "wav", "-ar", "16000", "-ac", "1"],
    },
    "m4a": {
        "label": "M4A（苹果/微信）",
        "ext": ".m4a",
        "ffmpeg_args": ["-f", "ipod", "-ar", "16000", "-ac", "1", "-b:a", "64k"],
    },
    "原格式(不转码)": {
        "label": "原格式（不转码，保留 silk/amr）",
        "ext": "",
        "ffmpeg_args": None,
    },
}

# 微信语音文件名前缀（PC 微信语音文件命名规则：msg_ + 时间戳.silk）
WECHAT_VOICE_PREFIX = "msg_"

# 默认目标根目录（单文件夹整合版：所有下载内容统一放这里，不分散到 C/D 盘）
DEFAULT_OUTPUT_ROOT = None  # 运行时动态计算为程序同级 ./下载的语音


def default_output_root() -> str:
    """返回默认下载根目录：程序同级目录下的 '下载的语音' 文件夹，保证可移植、单文件夹整合。"""
    import os
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "下载的语音")
