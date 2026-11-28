# -*- coding: utf-8 -*-
"""GUI 界面：主窗口。

布局（自上而下，简洁直观）：
  1. 语音源选择区：微信数据目录（自动探测 + 手动浏览）+ 扫描按钮
  2. 下载设置区：目标根文件夹（默认"下载的语音"，可改）+ 输出格式下拉
  3. 语音列表区：表格（发送者 / 日期 / 文件名 / 大小 / 时间），支持全选/多选
  4. 底部操作区：全选 / 清空选择 / 开始下载 + 进度条
"""

import os
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QComboBox, QFileDialog, QTableWidget, QTableWidgetItem, QProgressBar,
    QMessageBox, QGroupBox, QAbstractItemView, QHeaderView, QCheckBox,
    QSplitter,
)

from ..config import APP_NAME, APP_VERSION, OUTPUT_FORMATS, default_output_root
from ..core.scanner import LocalVoiceSource, detect_wechat_voice_dirs, VoiceMessage
from ..core.downloader import Downloader


class ScanThread(QThread):
    """后台扫描线程，避免卡界面。"""
    finished = Signal(list)

    def __init__(self, root_dir, parent=None):
        super().__init__(parent)
        self.root_dir = root_dir

    def run(self):
        src = LocalVoiceSource(self.root_dir)
        try:
            result = src.scan()
        except Exception:  # noqa: BLE001
            result = []
        self.finished.emit(result)


class DownloadThread(QThread):
    """后台下载线程。"""
    progress = Signal(int, int, str)
    done = Signal(int, str)

    def __init__(self, messages, output_root, fmt_key, parent=None):
        super().__init__(parent)
        self.messages = messages
        self.output_root = output_root
        self.fmt_key = fmt_key

    def run(self):
        dl = Downloader(self.output_root, self.fmt_key,
                        progress_cb=lambda d, t, m: self.progress.emit(d, t, m))
        ok, root = dl.download_many(self.messages)
        self.done.emit(ok, root)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.messages: list = []
        self._scan_thread = None
        self._dl_thread = None
        self._build_ui()
        self._auto_detect_dirs()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(820, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # 标题
        title = QLabel(f"{APP_NAME}")
        f = QFont()
        f.setPointSize(15)
        f.setBold(True)
        title.setFont(f)
        root.addWidget(title)

        # 1. 语音源区
        src_box = QGroupBox("① 选择微信语音来源")
        src_layout = QVBoxLayout(src_box)
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("数据目录："))
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("微信语音所在文件夹（可自动探测）")
        row1.addWidget(self.dir_edit, 1)
        self.browse_btn = QPushButton("浏览…")
        self.browse_btn.clicked.connect(self._browse_dir)
        row1.addWidget(self.browse_btn)
        self.scan_btn = QPushButton("扫描语音")
        self.scan_btn.clicked.connect(self._scan)
        row1.addWidget(self.scan_btn)
        src_layout.addLayout(row1)
        hint = QLabel("提示：程序会自动探测本机微信语音目录，也可点击「浏览…」手动指定。")
        hint.setStyleSheet("color:#888;")
        src_layout.addWidget(hint)
        root.addWidget(src_box)

        # 2. 下载设置区
        set_box = QGroupBox("② 下载设置")
        set_layout = QHBoxLayout(set_box)
        set_layout.addWidget(QLabel("保存到："))
        self.out_edit = QLineEdit(default_output_root())
        set_layout.addWidget(self.out_edit, 1)
        self.out_browse_btn = QPushButton("选择文件夹…")
        self.out_browse_btn.clicked.connect(self._browse_output)
        set_layout.addWidget(self.out_browse_btn)
        set_layout.addWidget(QLabel("  格式："))
        self.fmt_combo = QComboBox()
        for key, info in OUTPUT_FORMATS.items():
            self.fmt_combo.addItem(info["label"], key)
        # 默认选 mp3
        idx = self.fmt_combo.findData("mp3")
        if idx >= 0:
            self.fmt_combo.setCurrentIndex(idx)
        set_layout.addWidget(self.fmt_combo)
        root.addWidget(set_box)

        # 3. 语音列表区
        list_box = QGroupBox("③ 语音列表（按语音原始日期分类）")
        list_layout = QVBoxLayout(list_box)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["选择", "发送者", "语音日期", "文件名", "大小", "发送时间"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        list_layout.addWidget(self.table)

        self.count_label = QLabel("共 0 条语音")
        self.count_label.setStyleSheet("color:#555;")
        list_layout.addWidget(self.count_label)
        root.addWidget(list_box)

        # 4. 操作区
        op_layout = QHBoxLayout()
        self.select_all_btn = QPushButton("全选")
        self.select_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        self.clear_sel_btn = QPushButton("全不选")
        self.clear_sel_btn.clicked.connect(lambda: self._set_all_checked(False))
        self.dl_btn = QPushButton("开始下载")
        self.dl_btn.setStyleSheet(
            "QPushButton{background:#2d8cf0;color:white;font-weight:bold;"
            "padding:6px 24px;border-radius:4px;}"
            "QPushButton:hover{background:#1f7ae0;}")
        self.dl_btn.clicked.connect(self._download)
        op_layout.addWidget(self.select_all_btn)
        op_layout.addWidget(self.clear_sel_btn)
        op_layout.addStretch(1)
        op_layout.addWidget(self.dl_btn)
        root.addLayout(op_layout)

        # 进度条
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.status = QLabel("就绪")
        self.status.setStyleSheet("color:#888;")
        root.addWidget(self.status)

    # ---------- 槽函数 ----------
    def _auto_detect_dirs(self):
        dirs = detect_wechat_voice_dirs()
        if dirs and not self.dir_edit.text():
            self.dir_edit.setText(dirs[0])

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择微信语音目录", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _browse_output(self):
        d = QFileDialog.getExistingDirectory(self, "选择保存文件夹", self.out_edit.text())
        if d:
            self.out_edit.setText(d)

    def _scan(self):
        root_dir = self.dir_edit.text().strip()
        if not root_dir:
            QMessageBox.warning(self, "提示", "请先选择或填写微信语音目录。")
            return
        self.scan_btn.setEnabled(False)
        self.status.setText("正在扫描…")
        self._scan_thread = ScanThread(root_dir)
        self._scan_thread.finished.connect(self._on_scan_done)
        self._scan_thread.start()

    def _on_scan_done(self, messages):
        self.messages = messages
        self.scan_btn.setEnabled(True)
        self._fill_table(messages)
        self.status.setText(f"扫描完成，共 {len(messages)} 条语音。")

    def _fill_table(self, messages):
        self.table.setRowCount(0)
        self.table.setRowCount(len(messages))
        for row, vm in enumerate(messages):
            # 选择复选框
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked)
            self.table.setItem(row, 0, chk)

            self.table.setItem(row, 1, QTableWidgetItem(vm.sender))
            self.table.setItem(row, 2, QTableWidgetItem(vm.date_str))
            self.table.setItem(row, 3, QTableWidgetItem(vm.filename))
            self.table.setItem(row, 4, QTableWidgetItem(vm.size_human))
            self.table.setItem(row, 5, QTableWidgetItem(vm.time_str))
        self.count_label.setText(f"共 {len(messages)} 条语音")

    def _set_all_checked(self, checked):
        state = Qt.Checked if checked else Qt.Unchecked
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                item.setCheckState(state)

    def _selected_messages(self):
        selected = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.Checked:
                selected.append(self.messages[row])
        return selected

    def _download(self):
        selected = self._selected_messages()
        if not selected:
            QMessageBox.information(self, "提示", "请先勾选要下载的语音。")
            return
        out_root = self.out_edit.text().strip() or default_output_root()
        fmt_key = self.fmt_combo.currentData()
        if not os.path.isdir(out_root):
            try:
                os.makedirs(out_root, exist_ok=True)
            except OSError as e:
                QMessageBox.critical(self, "错误", f"无法创建保存目录：{e}")
                return

        self.dl_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.status.setText("开始下载…")

        self._dl_thread = DownloadThread(selected, out_root, fmt_key)
        self._dl_thread.progress.connect(self._on_progress)
        self._dl_thread.done.connect(self._on_download_done)
        self._dl_thread.start()

    def _on_progress(self, done, total, msg):
        if total > 0:
            self.progress.setValue(int(done / total * 100))
        self.status.setText(msg)

    def _on_download_done(self, ok, root):
        self.dl_btn.setEnabled(True)
        self.progress.setVisible(False)
        self.status.setText(f"下载完成：成功 {ok} 条，保存到 {root}")
        QMessageBox.information(
            self, "完成",
            f"已下载 {ok} 条语音。\n保存位置：{root}\n\n"
            f"文件已按「发送者 / 语音日期」分类整理。")
