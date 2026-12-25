# -*- coding: utf-8 -*-
"""
手机号过滤器 —— Windows / macOS 桌面应用

用法：
  1. 把多个 .txt 文档拖进窗口（每行一个手机号）
  2. 选择保存目录
  3. 点「开始过滤」

输出：
  unique.txt       去重后的全部号码（每个一行）
  duplicates.txt   出现次数 >= 2 的号码（已去重，每个一行）
  repeat_count.txt 重复号码及其出现次数（号码,次数，已去重）
  single.txt       只出现过 1 次的号码（每个一行）
  <文件名>_不重复.txt  每个输入文件各一份：
                   该文件中、在全部拖入文件里只出现 1 次的号码
                   （例：A.txt 里与 B.txt 有重复的号码不进 A_不重复.txt）
"""
import os
import re
import sys
import traceback
from collections import Counter
from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QAbstractItemView, QPushButton,
    QLineEdit, QFileDialog, QTextEdit, QMessageBox,
)

APP_TITLE = "手机号过滤器"
RESULT_DIR_NAME = "过滤结果"
MAX_LOG_ITEMS = 30  # 日志区最多展示的非法行条数


# ---------------------------------------------------------------- 核心逻辑
def normalize_number(raw):
    """规范化一行文本为 11 位手机号；不合法返回 None。
    处理：首尾空白、中间空格、横杠、括号、+86 / 86 区号前缀。
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # 干掉空白（含全角空格）、横杠、括号等常见分隔符
    s = re.sub(r"[\s\u3000\-—－()（）]", "", s)
    # 去掉国家码前缀
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("86") and len(s) == 13:
        s = s[2:]
    # 只接受 11 位 ASCII 数字
    if len(s) == 11 and s.isascii() and s.isdigit():
        return s
    return None


def read_text_lines(path):
    """按 UTF-8(BOM) → GBK → Latin-1 顺序尝试解码，返回行列表。"""
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(enc).splitlines()
        except UnicodeDecodeError:
            continue
    return []


def filter_numbers(files, out_dir):
    """读取所有文件 → 规范化 + 统计 → 写出结果。返回统计字典。"""
    counter = Counter()
    per_file_counters = []    # 每个文件各自一个 Counter，用于「各文件内都不重复」
    illegal = []          # (文件名, 行号, 原始内容)
    total_lines = 0
    blank_lines = 0

    for fp in files:
        name = os.path.basename(fp)
        file_counter = Counter()
        per_file_counters.append(file_counter)
        try:
            lines = read_text_lines(fp)
        except Exception as exc:                       # 单个文件坏了不影响整体
            illegal.append((name, 0, "文件读取失败: %s" % exc))
            continue
        for lineno, line in enumerate(lines, 1):
            total_lines += 1
            raw = line.strip()
            if not raw:
                blank_lines += 1
                continue
            number = normalize_number(raw)
            if number is None:
                illegal.append((name, lineno, raw))
            else:
                counter[number] += 1
                file_counter[number] += 1

    unique_numbers = list(counter.keys())              # 保持首次出现顺序
    duplicate_numbers = [n for n, cnt in counter.items() if cnt >= 2]
    single_numbers = [n for n, cnt in counter.items() if cnt == 1]

    os.makedirs(out_dir, exist_ok=True)
    unique_path = os.path.join(out_dir, "unique.txt")
    dup_path = os.path.join(out_dir, "duplicates.txt")
    count_path = os.path.join(out_dir, "repeat_count.txt")
    single_path = os.path.join(out_dir, "single.txt")
    # utf-8-sig 带 BOM，Windows 记事本/Excel 直接打开不乱码
    with open(unique_path, "w", encoding="utf-8-sig", newline="\n") as f:
        for number in unique_numbers:
            f.write(number + "\n")
    with open(dup_path, "w", encoding="utf-8-sig", newline="\n") as f:
        for number in duplicate_numbers:
            f.write(number + "\n")
    with open(count_path, "w", encoding="utf-8-sig", newline="\n") as f:
        for number in duplicate_numbers:
            f.write("%s,%d\n" % (number, counter[number]))
    with open(single_path, "w", encoding="utf-8-sig", newline="\n") as f:
        for number in single_numbers:
            f.write(number + "\n")

    # 每个输入文件各出一份 <文件名>_不重复.txt：
    # 内容是「本文件里、在全部拖入文件中只出现 1 次」的号码
    # （与其他文件有重复的号码，不会出现在任何一份 _不重复 文件里）
    file_unique = []
    taken_names = set()
    for fp, file_counter in zip(files, per_file_counters):
        numbers = [n for n in file_counter.keys() if counter[n] == 1]
        stem = Path(fp).stem or "未命名"
        out_name = "%s_不重复.txt" % stem
        if out_name in taken_names:              # 不同目录的同名文件，避免互相覆盖
            k = 2
            while "%s_%d_不重复.txt" % (stem, k) in taken_names:
                k += 1
            out_name = "%s_%d_不重复.txt" % (stem, k)
        taken_names.add(out_name)
        out_path = os.path.join(out_dir, out_name)
        with open(out_path, "w", encoding="utf-8-sig", newline="\n") as f:
            for number in numbers:
                f.write(number + "\n")
        file_unique.append({
            "source": fp,
            "name": out_name,
            "path": out_path,
            "numbers": numbers,
        })

    return {
        "total_lines": total_lines,
        "blank_lines": blank_lines,
        "valid_total": sum(counter.values()),
        "unique": unique_numbers,
        "duplicates": duplicate_numbers,
        "singles": single_numbers,
        "file_unique": file_unique,
        "illegal": illegal,
        "unique_path": unique_path,
        "dup_path": dup_path,
        "count_path": count_path,
        "single_path": single_path,
    }


# ---------------------------------------------------------------- 拖拽列表
class DropListWidget(QListWidget):
    filesDropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)

    def _txt_urls(self, event):
        paths = []
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return paths
        for url in mime.urls():
            local = url.toLocalFile()
            if local and os.path.isfile(local) and local.lower().endswith(".txt"):
                paths.append(local)
        return paths

    def dragEnterEvent(self, event):
        if self._txt_urls(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._txt_urls(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = self._txt_urls(event)
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()
        else:
            event.ignore()


# ---------------------------------------------------------------- 主窗口
class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.files = []
        self._init_ui()

    def _init_ui(self):
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(660, 540)

        tip = QLabel("把 txt 文档拖进下面的列表（每行一个手机号，可多选）")
        tip.setObjectName("tip")

        self.drop_list = DropListWidget()
        self.drop_list.filesDropped.connect(self.add_files)

        btn_add = QPushButton("添加文件")
        btn_add.clicked.connect(self.on_add_files)
        btn_remove = QPushButton("移除选中")
        btn_remove.clicked.connect(self.on_remove_selected)
        btn_clear = QPushButton("清空列表")
        btn_clear.clicked.connect(self.on_clear)
        btn_row = QHBoxLayout()
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_remove)
        btn_row.addWidget(btn_clear)
        btn_row.addStretch(1)

        dir_label = QLabel("保存目录：")
        self.dir_edit = QLineEdit()
        self.dir_edit.setReadOnly(True)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.dir_edit.setText(os.path.join(base_dir, RESULT_DIR_NAME))
        btn_browse = QPushButton("浏览...")
        btn_browse.clicked.connect(self.on_browse)
        dir_row = QHBoxLayout()
        dir_row.addWidget(dir_label)
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(btn_browse)

        self.btn_filter = QPushButton("开始过滤")
        self.btn_filter.setObjectName("primary")
        self.btn_filter.clicked.connect(self.on_filter)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("运行日志会显示在这里")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        root.addWidget(tip)
        root.addWidget(self.drop_list, 1)
        root.addLayout(btn_row)
        root.addLayout(dir_row)
        root.addWidget(self.btn_filter)
        root.addWidget(QLabel("运行日志："))
        root.addWidget(self.log, 1)

        self.setStyleSheet("""
            QWidget { background:#f4f6f9; color:#222;
                      font-family:'Microsoft YaHei','Segoe UI',sans-serif; font-size:10pt; }
            QLabel#tip { color:#555; font-size:10pt; }
            QListWidget, QLineEdit, QTextEdit { background:#fff;
                      border:1px solid #d3d8e0; border-radius:5px; padding:5px; }
            QListWidget::item { padding:4px 6px; }
            QListWidget::item:selected { background:#d6e6ff; }
            QPushButton { background:#fff; border:1px solid #c8ced9; border-radius:5px;
                          padding:7px 14px; min-width:72px; }
            QPushButton:hover { background:#eef3fb; }
            QPushButton#primary { background:#2d7ff9; color:#fff; border:none;
                                  font-weight:bold; padding:10px; }
            QPushButton#primary:hover { background:#1a6ee8; }
        """)

    # ------------------------------------------------------------ 文件操作
    def add_files(self, paths):
        added = 0
        for path in paths:
            if path not in self.files:
                self.files.append(path)
                self.drop_list.addItem(os.path.basename(path))
                added += 1
        if added:
            self._log("已添加 %d 个文件，当前共 %d 个。" % (added, len(self.files)))

    def on_add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择 txt 文档", "", "文本文件 (*.txt)"
        )
        if paths:
            self.add_files(paths)

    def on_remove_selected(self):
        rows = sorted(
            [idx.row() for idx in self.drop_list.selectedIndexes()], reverse=True
        )
        for row in rows:
            self.drop_list.takeItem(row)
            self.files.pop(row)
        if rows:
            self._log("已移除 %d 个文件。" % len(rows))

    def on_clear(self):
        self.drop_list.clear()
        self.files.clear()
        self._log("列表已清空。")

    def on_browse(self):
        folder = QFileDialog.getExistingDirectory(
            self, "选择保存目录", self.dir_edit.text() or ""
        )
        if folder:
            self.dir_edit.setText(folder)

    def _log(self, text):
        self.log.append(text)

    # ------------------------------------------------------------ 过滤
    def on_filter(self):
        if not self.files:
            QMessageBox.warning(self, APP_TITLE, "请先拖入或添加 txt 文件。")
            return
        out_dir = self.dir_edit.text().strip()
        if not out_dir:
            QMessageBox.warning(self, APP_TITLE, "请先选择保存目录。")
            return
        missing = [f for f in self.files if not os.path.isfile(f)]
        if missing:
            QMessageBox.warning(
                self, APP_TITLE,
                "以下文件已不存在，请移除后重试：\n%s"
                % "\n".join(os.path.basename(f) for f in missing),
            )
            return

        self.btn_filter.setEnabled(False)
        self._log("=" * 46)
        self._log("开始处理 %d 个文件..." % len(self.files))
        QApplication.processEvents()
        try:
            result = filter_numbers(self.files, out_dir)
        except Exception as exc:
            self.btn_filter.setEnabled(True)
            self._log("处理失败：%s" % exc)
            QMessageBox.critical(self, APP_TITLE, "处理失败：%s" % exc)
            return
        self.btn_filter.setEnabled(True)

        self._log("扫描行数：%d（空行 %d）" % (
            result["total_lines"], result["blank_lines"]))
        self._log("有效号码：%d 个（含重复）" % result["valid_total"])
        self._log("去重后号码：%d 个" % len(result["unique"]))
        self._log("重复号码：%d 个" % len(result["duplicates"]))
        self._log("只出现 1 次的号码：%d 个" % len(result["singles"]))
        for item in result["file_unique"]:
            self._log("%s：%d 个（该文件里不重复的号码）"
                      % (item["name"], len(item["numbers"])))
        if result["illegal"]:
            self._log("非法行数：%d 行（下面最多显示 %d 条）"
                      % (len(result["illegal"]), MAX_LOG_ITEMS))
            for name, lineno, raw in result["illegal"][:MAX_LOG_ITEMS]:
                pos = ("第 %d 行" % lineno) if lineno else ""
                self._log("  · %s %s → %s" % (name, pos, raw[:60]))
        else:
            self._log("非法行数：0")

        self._log("已保存：")
        self._log("  %s" % result["unique_path"])
        self._log("  %s" % result["dup_path"])
        self._log("  %s" % result["count_path"])
        self._log("  %s" % result["single_path"])
        for item in result["file_unique"]:
            self._log("  %s" % item["path"])
        unique_desc = "\n".join(
            "%s：%d 个" % (item["name"], len(item["numbers"]))
            for item in result["file_unique"]
        )
        QMessageBox.information(
            self, APP_TITLE,
            "过滤完成！\n\n去重号码：%d 个\n重复号码：%d 个\n"
            "只出现 1 次：%d 个\n非法行：%d 行\n\n"
            "各文件不重复：\n%s\n\n"
            "结果已保存到：\n%s"
            % (len(result["unique"]), len(result["duplicates"]),
               len(result["singles"]), len(result["illegal"]),
               unique_desc, out_dir),
        )


# ---------------------------------------------------------------- 异常兜底
def _install_excepthook():
    def hook(exc_type, exc_value, exc_tb):
        detail = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            log_path = Path(__file__).with_name("error.log")
            log_path.write_text(detail, encoding="utf-8")
        except Exception:
            pass
        try:
            QMessageBox.critical(
                None, APP_TITLE,
                "程序出错：%s\n\n详情已写入 error.log" % exc_value,
            )
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def _run_selftest():
    """打包后环境自检：exe --selftest，结果写入 selftest_result.txt。"""
    import tempfile
    result = []
    try:
        from PyQt5.QtWidgets import QApplication as _QA
        _app = _QA.instance() or _QA([])
        result.append("QT_OK")
        with tempfile.TemporaryDirectory() as tmp:
            file_a = os.path.join(tmp, "A.txt")
            file_b = os.path.join(tmp, "B.txt")
            Path(file_a).write_text(
                "13500000000\n13600000000\n13400000000\n", encoding="utf-8")
            Path(file_b).write_text(
                "13888888888\n13500000000\n13700000000\n", encoding="utf-8")
            out = os.path.join(tmp, "out")
            r = filter_numbers([file_a, file_b], out)
            got_u = Path(r["unique_path"]).read_text(encoding="utf-8-sig").splitlines()
            got_d = Path(r["dup_path"]).read_text(encoding="utf-8-sig").splitlines()
            got_c = Path(r["count_path"]).read_text(encoding="utf-8-sig").splitlines()
            got_s = Path(r["single_path"]).read_text(encoding="utf-8-sig").splitlines()
            assert got_u == ["13500000000", "13600000000", "13400000000",
                             "13888888888", "13700000000"], got_u
            assert got_d == ["13500000000"], got_d
            assert got_c == ["13500000000,2"], got_c
            assert got_s == ["13600000000", "13400000000",
                             "13888888888", "13700000000"], got_s
            by_name = {it["name"]: it for it in r["file_unique"]}
            assert set(by_name) == {"A_不重复.txt", "B_不重复.txt"}, set(by_name)
            got_fa = Path(by_name["A_不重复.txt"]["path"]).read_text(
                encoding="utf-8-sig").splitlines()
            got_fb = Path(by_name["B_不重复.txt"]["path"]).read_text(
                encoding="utf-8-sig").splitlines()
            assert got_fa == ["13600000000", "13400000000"], got_fa
            assert got_fb == ["13888888888", "13700000000"], got_fb
            result.append("FILTER_OK")
    except Exception as exc:
        result.append("FAIL: %s" % exc)
    Path("selftest_result.txt").write_text("\n".join(result), encoding="utf-8")
    return 0 if result[-1] == "FILTER_OK" else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_run_selftest())
    _install_excepthook()
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())
