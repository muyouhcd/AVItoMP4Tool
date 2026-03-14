import sys
import os
import subprocess
from pathlib import Path

# ==================== 配置区域 ====================
# 修改这里为你的实际路径（如果不对的话）
FFMPEG_PATH = r"C:\Program Files\ffmpeg-8.0.1-essentials_build\bin\ffmpeg.exe"
# =================================================

# 自动查找 FFmpeg
def find_ffmpeg():
    # 1. 优先使用上面配置的路径
    if os.path.exists(FFMPEG_PATH):
        return FFMPEG_PATH
    
    # 2. 尝试系统命令
    try:
        subprocess.run([FFMPEG_PATH, '-version'], 
                      capture_output=True, check=True)
        return FFMPEG_PATH
    except:
        pass
    
    # 3. 尝试 PATH 环境变量
    try:
        result = subprocess.run(['ffmpeg', '-version'], 
                              capture_output=True, 
                              text=True, shell=True)
        if result.returncode == 0:
            return 'ffmpeg'
    except:
        pass
    
    return None

FFMPEG_CMD = find_ffmpeg()

# 修复中文输出乱码
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

if FFMPEG_CMD is None:
    print("错误：找不到 FFmpeg，请修改脚本第7行的 FFMPEG_PATH")
    print(f"当前设置: {FFMPEG_PATH}")
    print(f"文件存在: {os.path.exists(FFMPEG_PATH)}")
else:
    print(f"FFmpeg 路径: {FFMPEG_CMD}")

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QListWidget, QListWidgetItem,
                             QLabel, QProgressBar, QFileDialog, QMessageBox,
                             QAbstractItemView)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent

class ConvertThread(QThread):
    progress = pyqtSignal(int, int, str)
    finished_signal = pyqtSignal(bool, str)
    log_signal = pyqtSignal(str)
    
    def __init__(self, file_list, output_dir):
        super().__init__()
        self.file_list = file_list
        self.output_dir = output_dir
        self.is_running = True
        
    def run(self):
        total = len(self.file_list)
        success_count = 0
        
        for i, file_path in enumerate(self.file_list):
            if not self.is_running:
                break
                
            file_name = os.path.basename(file_path)
            base_name = os.path.splitext(file_name)[0]
            output_path = os.path.join(self.output_dir, f"{base_name}.mp4")
            
            self.progress.emit(i + 1, total, file_name)
            self.log_signal.emit(f"正在转换: {file_name}")
            
            try:
                # 使用 FFMPEG_CMD 而不是硬编码 'ffmpeg'
                cmd = [
                    FFMPEG_CMD, '-y', '-i', file_path,
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                    '-c:a', 'aac', '-b:a', '128k',
                    '-movflags', '+faststart',
                    output_path
                ]
                
                result = subprocess.run(
                    cmd, 
                    capture_output=True, 
                    text=True,
                    encoding='utf-8',
                    errors='ignore',
                    shell=False  # 使用完整路径时不需要 shell
                )
                
                if result.returncode == 0 and os.path.exists(output_path):
                    success_count += 1
                    self.log_signal.emit(f"✓ 成功: {file_name}")
                else:
                    self.log_signal.emit(f"✗ 失败: {file_name}")
                    
            except Exception as e:
                self.log_signal.emit(f"✗ 异常: {file_name} - {str(e)}")
        
        self.finished_signal.emit(
            success_count == total, 
            f"完成 {success_count}/{total}"
        )
    
    def stop(self):
        self.is_running = False

class DropListWidget(QListWidget):
    files_dropped = pyqtSignal(list)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragEnabled(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setStyleSheet(self.styleSheet().replace("border: 2px dashed #ccc", "border: 2px dashed #4CAF50; background: #e8f5e9"))
        else:
            event.ignore()
    
    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
    
    def dragLeaveEvent(self, event):
        self.setStyleSheet("""
            QListWidget {
                border: 2px dashed #ccc;
                border-radius: 8px;
                padding: 10px;
                background: #f9f9f9;
            }
            QListWidget::item {
                padding: 8px;
                border-radius: 4px;
                margin: 2px;
            }
            QListWidget::item:selected {
                background: #2196F3;
                color: white;
            }
        """)
    
    def dropEvent(self, event: QDropEvent):
        self.dragLeaveEvent(None)
        
        if not event.mimeData().hasUrls():
            event.ignore()
            return
            
        event.acceptProposedAction()
        
        files = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                file_path = os.path.normpath(url.toLocalFile())
                
                if os.path.isfile(file_path) and file_path.lower().endswith('.avi'):
                    files.append(file_path)
                elif os.path.isdir(file_path):
                    for root, dirs, filenames in os.walk(file_path):
                        for filename in filenames:
                            if filename.lower().endswith('.avi'):
                                files.append(os.path.join(root, filename))
        
        if files:
            self.files_dropped.emit(files)

class AVIConverter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AVI 转 MP4 转换器")
        self.setMinimumSize(800, 600)
        
        self.files_to_convert = []
        self.converter_thread = None
        
        self.init_ui()
        
        # 检查 FFmpeg
        if FFMPEG_CMD is None:
            QMessageBox.critical(self, "错误", 
                f"找不到 FFmpeg！\n\n请确认文件存在:\n{FFMPEG_PATH}\n\n"
                f"或修改脚本第7行的路径为你的实际安装位置")
            self.convert_btn.setEnabled(False)
        else:
            self.log(f"FFmpeg 就绪: {FFMPEG_CMD}")
        
    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        title = QLabel("🎬 AVI 转 MP4 批量转换工具")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2196F3;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        
        hint = QLabel("拖放 AVI 文件/文件夹到下方，或点击添加按钮")
        hint.setStyleSheet("color: #666;")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        
        self.file_list = DropListWidget()
        self.file_list.files_dropped.connect(self.add_files)
        self.file_list.setStyleSheet("""
            QListWidget {
                border: 2px dashed #ccc;
                border-radius: 8px;
                padding: 10px;
                background: #f9f9f9;
                min-height: 200px;
            }
            QListWidget::item {
                padding: 8px;
                border-radius: 4px;
                margin: 2px;
            }
            QListWidget::item:selected {
                background: #2196F3;
                color: white;
            }
        """)
        layout.addWidget(self.file_list)
        
        btn_layout = QHBoxLayout()
        
        self.add_btn = QPushButton("📁 添加文件")
        self.add_btn.clicked.connect(self.select_files)
        
        self.add_folder_btn = QPushButton("📂 添加文件夹")
        self.add_folder_btn.clicked.connect(self.select_folder)
        
        self.remove_btn = QPushButton("🗑️ 删除选中")
        self.remove_btn.clicked.connect(self.remove_selected)
        
        self.clear_btn = QPushButton("🧹 清空")
        self.clear_btn.clicked.connect(self.clear_files)
        
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.add_folder_btn)
        btn_layout.addWidget(self.remove_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        output_layout = QHBoxLayout()
        self.output_label = QLabel("输出目录: 默认（原文件目录）")
        self.output_label.setStyleSheet("color: #333; padding: 5px;")
        output_layout.addWidget(self.output_label)
        
        self.output_btn = QPushButton("📂 更改输出目录")
        self.output_btn.clicked.connect(self.select_output_dir)
        output_layout.addWidget(self.output_btn)
        layout.addLayout(output_layout)
        
        self.output_dir = None
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel("就绪")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)
        
        self.convert_btn = QPushButton("🚀 开始转换")
        self.convert_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-size: 16px;
                font-weight: bold;
                padding: 12px;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #45a049; }
            QPushButton:disabled { background-color: #cccccc; }
        """)
        self.convert_btn.clicked.connect(self.start_conversion)
        layout.addWidget(self.convert_btn)
        
        self.log_list = QListWidget()
        self.log_list.setMaximumHeight(150)
        layout.addWidget(self.log_list)
        
    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择 AVI 文件", "", "AVI 文件 (*.avi)")
        if files:
            self.add_files(files)
    
    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            avi_files = []
            for root, dirs, files in os.walk(folder):
                for file in files:
                    if file.lower().endswith('.avi'):
                        avi_files.append(os.path.join(root, file))
            if avi_files:
                self.add_files(avi_files)
    
    def add_files(self, files):
        new_files = [f for f in files if f not in self.files_to_convert]
        self.files_to_convert.extend(new_files)
        
        for file_path in new_files:
            item = QListWidgetItem(f"📹 {os.path.basename(file_path)}")
            item.setToolTip(file_path)
            item.setData(Qt.ItemDataRole.UserRole, file_path)
            self.file_list.addItem(item)
        
        self.update_status()
        self.log(f"添加 {len(new_files)} 个文件，共 {len(self.files_to_convert)} 个")
    
    def remove_selected(self):
        for item in self.file_list.selectedItems():
            file_path = item.data(Qt.ItemDataRole.UserRole)
            if file_path in self.files_to_convert:
                self.files_to_convert.remove(file_path)
            self.file_list.takeItem(self.file_list.row(item))
        self.update_status()
    
    def clear_files(self):
        self.files_to_convert.clear()
        self.file_list.clear()
        self.update_status()
    
    def select_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if dir_path:
            self.output_dir = dir_path
            self.output_label.setText(f"输出目录: {dir_path}")
    
    def update_status(self):
        count = len(self.files_to_convert)
        self.status_label.setText(f"待转换: {count} 个文件")
        self.convert_btn.setEnabled(count > 0 and FFMPEG_CMD is not None)
    
    def log(self, message):
        from datetime import datetime
        time_str = datetime.now().strftime("%H:%M:%S")
        self.log_list.addItem(f"[{time_str}] {message}")
        self.log_list.scrollToBottom()
    
    def start_conversion(self):
        if not self.files_to_convert:
            return
        
        output_dir = self.output_dir or os.path.dirname(self.files_to_convert[0])
        
        self.set_ui_enabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(self.files_to_convert))
        self.progress_bar.setValue(0)
        
        self.converter_thread = ConvertThread(self.files_to_convert.copy(), output_dir)
        self.converter_thread.progress.connect(self.update_progress)
        self.converter_thread.finished_signal.connect(self.conversion_finished)
        self.converter_thread.log_signal.connect(self.log)
        self.converter_thread.start()
    
    def update_progress(self, current, total, filename):
        self.progress_bar.setValue(current)
        self.status_label.setText(f"({current}/{total}) {filename}")
    
    def conversion_finished(self, success, message):
        self.set_ui_enabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText(message)
        QMessageBox.information(self, "完成", message)
        self.log(message)
    
    def set_ui_enabled(self, enabled):
        for btn in [self.add_btn, self.add_folder_btn, self.remove_btn, 
                   self.clear_btn, self.output_btn, self.convert_btn]:
            btn.setEnabled(enabled)
        self.file_list.setEnabled(enabled)

def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = AVIConverter()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()