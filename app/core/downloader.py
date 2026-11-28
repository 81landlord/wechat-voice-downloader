# -*- coding: utf-8 -*-
"""核心：下载与转码模块。

下载策略（单文件夹整合版）：
    目标根目录（默认程序同级的"下载的语音"）
        └── <发送者>
            └── <语音日期 YYYY-MM-DD>
                └── <原文件名>.<目标扩展名>

关键点：
  - 按"语音本身的日期"（非下载日期）分类，日期从语音文件名的时间戳解析。
  - 全部内容统一放在一个可移植的根目录下，避免分散在 C 盘 / D 盘。
  - 转码优先使用 ffmpeg（silk/amr -> mp3/wav/m4a）；未安装 ffmpeg 时，
    对 wav/mp3 等可直接复制的格式退化为直接复制，silk/amr 则原样复制并提示。
"""

import os
import shutil
import subprocess
from typing import Callable, List, Optional

from .scanner import VoiceMessage
from ..config import OUTPUT_FORMATS


def _find_ffmpeg() -> Optional[str]:
    """查找 ffmpeg 可执行文件。"""
    # 1) 程序自带 ffmpeg（bin 目录）
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local = os.path.join(base, "bin", "ffmpeg.exe")
    if os.path.isfile(local):
        return local
    # 2) 系统 PATH
    for name in ("ffmpeg", "ffmpeg.exe"):
        p = shutil.which(name)
        if p:
            return p
    return None


class Downloader:
    """执行下载与转码。"""

    def __init__(self, output_root: str, fmt_key: str = "mp3",
                 progress_cb: Optional[Callable[[int, int, str], None]] = None):
        self.output_root = output_root
        self.fmt_key = fmt_key
        self.fmt = OUTPUT_FORMATS[fmt_key]
        self.progress_cb = progress_cb
        self.ffmpeg = _find_ffmpeg()

    def _notify(self, done: int, total: int, msg: str):
        if self.progress_cb:
            self.progress_cb(done, total, msg)

    def _target_dir(self, vm: VoiceMessage) -> str:
        """按 <发送者>/<日期> 生成目标目录。"""
        safe_sender = _sanitize(vm.sender)
        return os.path.join(self.output_root, safe_sender, vm.date_str)

    def _target_path(self, vm: VoiceMessage) -> str:
        d = self._target_dir(vm)
        base = os.path.splitext(vm.filename)[0]
        ext = self.fmt["ext"] or os.path.splitext(vm.filename)[1]
        return os.path.join(d, base + ext)

    def download_one(self, vm: VoiceMessage) -> str:
        """下载/转换单条语音，返回目标文件路径。"""
        os.makedirs(self._target_dir(vm), exist_ok=True)
        dst = self._target_path(vm)
        # 去重：已存在则跳过（幂等）
        if os.path.isfile(dst):
            return dst

        src = vm.source_path
        if self.fmt["ffmpeg_args"] is None or not self.ffmpeg:
            # 原格式，或无法转码 -> 直接复制
            shutil.copy2(src, dst)
            return dst

        # 转码
        args = [self.ffmpeg, "-y", "-i", src]
        args += self.fmt["ffmpeg_args"]
        args += [dst]
        try:
            subprocess.run(args, check=True,
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.CalledProcessError:
            # 转码失败则原样复制，保证不丢数据
            shutil.copy2(src, dst)
        return dst

    def download_many(self, messages: List[VoiceMessage]) -> tuple:
        """批量下载，返回 (成功数, 目标根目录)。"""
        total = len(messages)
        done = 0
        for i, vm in enumerate(messages):
            self._notify(i, total, f"正在处理：{vm.filename}")
            try:
                self.download_one(vm)
                done += 1
            except Exception as e:  # noqa: BLE001
                self._notify(i, total, f"失败：{vm.filename} ({e})")
        self._notify(total, total, "完成")
        return done, self.output_root


def _sanitize(name: str) -> str:
    """清理非法文件/目录字符。"""
    for ch in '\\/:*?"<>|':
        name = name.replace(ch, "_")
    name = name.strip().strip(".")
    return name or "未知用户"
