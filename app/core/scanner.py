# -*- coding: utf-8 -*-
"""核心：微信语音文件扫描与解析模块。

微信 PC 端语音文件存储规则（微信 3.x）：
- 语音文件保存在各账号目录下，典型路径：
    <微信安装目录>/Files/<账号wxid>/MsgAttach/<md5>.silk
    或 <文档>/xwechat_files/<wxid>/msg/voice/  （新版 4.x）
- 文件命名：msg_<unix时间戳>.silk（旧版）或 msg_<时间戳>.aud / <md5>.silk
- 时间戳为语音消息的发送时间（Unix 秒），即"语音本身的日期"。

本模块提供一个抽象 VoiceSource，方便扩展为：
  1. 本地目录扫描（默认，直接扫微信语音文件夹）
  2. 数据库读取（从微信本地 SQLite 库解析消息与语音映射）
"""

import os
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class VoiceMessage:
    """一条微信语音消息。"""
    source_path: str          # 源语音文件绝对路径
    filename: str             # 文件名
    timestamp: int            # 语音发送时间（Unix 秒）
    date_str: str             # 语音日期 YYYY-MM-DD
    sender: str               # 发送者（用户名/备注，未识别时为文件名/默认）
    size: int                 # 文件大小（字节）
    duration_ms: int = 0      # 时长（毫秒，可选，silk 头可解析）

    @property
    def size_human(self) -> str:
        s = self.size
        if s < 1024:
            return f"{s} B"
        elif s < 1024 * 1024:
            return f"{s / 1024:.1f} KB"
        else:
            return f"{s / 1024 / 1024:.1f} MB"

    @property
    def time_str(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.timestamp))


# 时间戳提取正则
_TIMESTAMP_RE = re.compile(r"(\d{9,13})")


def _extract_timestamp(name: str) -> Optional[int]:
    """从文件名提取时间戳。

    微信语音文件名形如 msg_1623456789.silk（10 位秒级）或 13 位毫秒级。
    """
    m = _TIMESTAMP_RE.search(name)
    if not m:
        return None
    ts = int(m.group(1))
    # 13 位毫秒 -> 秒
    if ts >= 1_000_000_000_000:
        ts //= 1000
    # 合理性校验：1970 ~ 2100 之间
    if ts < 0 or ts > 4_102_444_800:
        return None
    return ts


def _guess_sender(name: str, parent: str) -> str:
    """尽力识别发送者。

    微信语音文件本身不带用户名，但目录层级（账号 wxid）可用于区分"谁的微信"。
    若文件名含 wxid/昵称信息则提取；否则回退为父目录名或 '未知用户'。
    """
    # 常见：文件名或路径中包含 wxid_xxxx 或昵称
    m = re.search(r"(wxid_[A-Za-z0-9_-]+)", name + " " + parent)
    if m:
        return m.group(1)
    # 回退：父目录名（若是非默认目录）
    pname = os.path.basename(parent.rstrip("\\/"))
    if pname and pname.lower() not in ("voice", "msgattach", "msg", "files", "file"):
        return pname
    return "未知用户"


class LocalVoiceSource:
    """本地目录扫描数据源：递归扫描指定目录下的微信语音文件。"""

    def __init__(self, root_dir: str):
        self.root_dir = root_dir

    def scan(self) -> List[VoiceMessage]:
        from ..config import SOURCE_EXTENSIONS, WECHAT_VOICE_PREFIX

        result: List[VoiceMessage] = []
        if not self.root_dir or not os.path.isdir(self.root_dir):
            return result

        for dirpath, _dirnames, filenames in os.walk(self.root_dir):
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                # 只认微信语音文件：msg_ 前缀 或 已知语音后缀
                if not (fn.startswith(WECHAT_VOICE_PREFIX) or ext in SOURCE_EXTENSIONS):
                    continue
                full = os.path.join(dirpath, fn)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue

                ts = _extract_timestamp(fn)
                if ts is None:
                    # 无时间戳则用文件修改时间兜底
                    ts = int(os.path.getmtime(full))
                date_str = time.strftime("%Y-%m-%d", time.localtime(ts))

                result.append(
                    VoiceMessage(
                        source_path=full,
                        filename=fn,
                        timestamp=ts,
                        date_str=date_str,
                        sender=_guess_sender(fn, dirpath),
                        size=size,
                    )
                )

        # 按时间戳升序
        result.sort(key=lambda v: v.timestamp)
        return result


def detect_wechat_voice_dirs() -> List[str]:
    """自动探测本机微信语音文件目录，返回候选目录列表（供界面下拉选择）。

    覆盖常见微信 PC 版安装/数据目录：
      - 微信 3.x：<文档>/WeChat Files/<wxid>/...、<文档>/xwechat_files/...
      - 微信 4.x：<文档>/xwechat_files/<wxid>/msg/voice/
      - 自定义安装盘符下的 Files 目录
    """
    import string

    candidates: List[str] = []
    doc_dir = os.path.expanduser("~/Documents")
    user_home = os.path.expanduser("~")

    # 1) 文档目录下的常见数据目录
    for base_name in ("WeChat Files", "xwechat_files", "wechat_files"):
        p = os.path.join(doc_dir, base_name)
        if os.path.isdir(p):
            candidates.append(p)

    # 2) 遍历各盘符根目录下可能的微信数据目录
    for drive in string.ascii_uppercase:
        root = f"{drive}:\\"
        if not os.path.isdir(root):
            continue
        for name in ("WeChat Files", "xwechat_files", "wechat_files", "Files"):
            p = os.path.join(root, name)
            if os.path.isdir(p):
                candidates.append(p)

    # 3) 常见安装目录
    for p in (
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Tencent", "WeChat"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Tencent", "WeChat"),
        os.path.join(user_home, "AppData", "Roaming", "Tencent", "WeChat"),
    ):
        if os.path.isdir(p):
            candidates.append(p)

    # 去重、去空
    seen = set()
    out = []
    for c in candidates:
        c = os.path.normpath(c)
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out
