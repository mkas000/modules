#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
主窗口模块
DOCX智能处理器的主用户界面
"""

import os
import sys
import time
from pathlib import Path
from typing import Dict, List
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                            QLabel, QPushButton, QProgressBar, QTabWidget,
                            QGroupBox, QGridLayout, QComboBox, QTextEdit,
                            QListWidget, QListWidgetItem, QFileDialog,
                            QMessageBox, QApplication)
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QFont

# 导入Web引擎组件
from PyQt5.QtWebEngineWidgets import QWebEngineView

# 导入其他模块
try:
    # 相对导入（作为模块使用时）
    from .docx_table_extractor import DocxTableExtractor
    from .processing_thread import ProcessingThread
    from .html_review_dialog import HtmlReviewDialog
    from .kb_management import KnowledgeManagementGUI
except ImportError:
    # 绝对导入（直接运行时）
    from docx_table_extractor import DocxTableExtractor
    from processing_thread import ProcessingThread  
    from html_review_dialog import HtmlReviewDialog
    from kb_management import KnowledgeManagementGUI

# 导入外部依赖
try:
    from knowledge_base import KnowledgeDatabase
    from unified_ai_client import UnifiedAIClient
    
    print("✅ 成功导入AI和知识库模块")
    
except ImportError as e:
    print(f"警告：无法导入外部依赖 - {e}")
    KnowledgeDatabase = None
    UnifiedAIClient = None


class DocxSmartProcessor(QMainWindow):
    """DOCX智能处理器主窗口"""
    
    def __init__(self):
        super().__init__()
        self.docx_file = None
        self.kb_database = None
        self.ai_client = None
        self.results = None
        self.model_id_map = {}  # 模型显示名称到ID的映射
        self.extracted_tables = []  # 提取的表格列表
        self.selected_table_indices = []  # 选中的表格索引
        self.kb_management_window = None  # 知识库管理窗口实例
        
        self.init_ui()
        self.init_components()
    
    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle("DOCX智能处理器 - 表格AI填充系统")
        self.setGeometry(100, 100, 1200, 800)
        
        # 设置样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #cccccc;
                border-radius: 5px;
                margin-top: 1ex;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 5px;
            }
        """)
        
        # 中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        
        # 标题
        title_label = QLabel("🤖 DOCX智能处理器")
        title_label.setFont(QFont("Arial", 18, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("color: #2c3e50; margin: 10px;")
        main_layout.addWidget(title_label)
        
        # 选项卡
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # 创建选项卡
        self.create_process_tab()
        self.create_results_tab()
        self.create_settings_tab()
    
    def create_process_tab(self):
        """创建处理选项卡"""
        process_widget = QWidget()
        layout = QVBoxLayout(process_widget)
        
        # 文件选择组
        file_group = QGroupBox("📁 文件选择")
        file_layout = QVBoxLayout(file_group)
        
        # DOCX文件选择
        docx_layout = QHBoxLayout()
        self.docx_label = QLabel("📄 未选择DOCX文件")
        self.docx_button = QPushButton("选择DOCX文件")
        self.docx_button.clicked.connect(self.select_docx_file)
        
        docx_layout.addWidget(self.docx_label)
        docx_layout.addWidget(self.docx_button)
        file_layout.addLayout(docx_layout)
        
        layout.addWidget(file_group)
        
        # 表格选择组
        table_group = QGroupBox("📋 表格选择")
        table_layout = QVBoxLayout(table_group)
        
        # 表格选择说明
        table_info_label = QLabel("📌 选择要处理的表格（提取表格后显示）")
        table_info_label.setStyleSheet("color: #666; font-size: 12px;")
        table_layout.addWidget(table_info_label)
        
        # 表格列表
        self.table_list = QListWidget()
        self.table_list.setSelectionMode(QListWidget.MultiSelection)
        self.table_list.setMaximumHeight(150)
        self.table_list.setVisible(False)
        self.table_list.itemSelectionChanged.connect(self._update_selection_status)
        table_layout.addWidget(self.table_list)
        
        # 表格操作按钮
        table_buttons_layout = QHBoxLayout()
        
        self.extract_tables_button = QPushButton("🔍 提取表格列表")
        self.extract_tables_button.setEnabled(False)
        self.extract_tables_button.clicked.connect(self.extract_tables_preview)
        table_buttons_layout.addWidget(self.extract_tables_button)
        
        self.select_all_button = QPushButton("✅ 全选")
        self.select_all_button.setEnabled(False)
        self.select_all_button.clicked.connect(self.select_all_tables)
        table_buttons_layout.addWidget(self.select_all_button)
        
        self.clear_selection_button = QPushButton("❌ 清空选择")
        self.clear_selection_button.setEnabled(False)
        self.clear_selection_button.clicked.connect(self.clear_table_selection)
        table_buttons_layout.addWidget(self.clear_selection_button)
        
        table_layout.addLayout(table_buttons_layout)
        
        # 选择状态显示
        self.table_status_label = QLabel("📝 等待提取表格...")
        self.table_status_label.setStyleSheet("color: #666; font-size: 12px;")
        table_layout.addWidget(self.table_status_label)
        
        layout.addWidget(table_group)
        
        # 处理控制组
        control_group = QGroupBox("🎛️ 处理控制")
        control_layout = QVBoxLayout(control_group)
        
        # 开始处理按钮
        self.process_button = QPushButton("🚀 开始智能处理")
        self.process_button.setEnabled(False)
        self.process_button.clicked.connect(self.start_processing)
        control_layout.addWidget(self.process_button)
        
        # 进度显示
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        control_layout.addWidget(self.progress_bar)
        
        # 状态显示
        self.status_label = QLabel("⏳ 等待开始...")
        control_layout.addWidget(self.status_label)
        
        # 阶段显示
        self.stage_label = QLabel("")
        self.stage_label.setStyleSheet("color: #3498db; font-weight: bold;")
        control_layout.addWidget(self.stage_label)
        
        layout.addWidget(control_group)
        
        # 处理步骤说明
        steps_group = QGroupBox("📋 处理步骤")
        steps_layout = QVBoxLayout(steps_group)
        
        steps_text = """
1. 📄 提取DOCX中的所有表格XML
2. 🔄 将表格XML转换为HTML格式
3. 🤖 使用AI根据知识库智能填充HTML表格
4. 👁️ 用户检查和修改AI填充的表格内容
5. 🔄 将确认后的HTML转换回XML格式
6. 📝 在原DOCX中替换表格，生成新文件
        """
        
        steps_label = QLabel(steps_text)
        steps_label.setStyleSheet("color: #555; line-height: 1.5;")
        steps_layout.addWidget(steps_label)
        
        layout.addWidget(steps_group)
        
        self.tab_widget.addTab(process_widget, "🔄 智能处理")
    
    def create_results_tab(self):
        """创建结果选项卡"""
        results_widget = QWidget()
        layout = QVBoxLayout(results_widget)
        
        # 结果概览
        overview_group = QGroupBox("📊 处理结果概览")
        overview_layout = QVBoxLayout(overview_group)
        
        self.overview_label = QLabel("尚未处理任何文件")
        overview_layout.addWidget(self.overview_label)
        
        layout.addWidget(overview_group)
        
        # 表格列表
        tables_group = QGroupBox("📋 处理的表格")
        tables_layout = QVBoxLayout(tables_group)
        
        self.tables_list = QListWidget()
        self.tables_list.itemClicked.connect(self.on_table_selected)
        tables_layout.addWidget(self.tables_list)
        
        layout.addWidget(tables_group)
        
        # 详细信息
        details_group = QGroupBox("🔍 表格详情")
        details_layout = QVBoxLayout(details_group)
        
        # 创建标签页显示详情
        self.details_tabs = QTabWidget()
        
        # HTML预览 - 使用Web引擎显示  
        self.html_preview_display = QWebEngineView()
        self.details_tabs.addTab(self.html_preview_display, "📱 Web预览")
        
        # 新XML - 保持文本显示
        self.new_xml_display = QTextEdit()
        self.new_xml_display.setReadOnly(True)
        self.details_tabs.addTab(self.new_xml_display, "📄 XML内容")
        
        # 时间统计 - 保持文本显示
        self.timing_display = QTextEdit()
        self.timing_display.setReadOnly(True)
        self.details_tabs.addTab(self.timing_display, "⏱️ 时间统计")
        
        details_layout.addWidget(self.details_tabs)
        
        layout.addWidget(details_group)
        
        self.tab_widget.addTab(results_widget, "📊 处理结果")
    
    def create_settings_tab(self):
        """创建设置选项卡"""
        settings_widget = QWidget()
        layout = QVBoxLayout(settings_widget)
        
        # AI设置组
        ai_group = QGroupBox("🤖 AI设置")
        ai_layout = QGridLayout(ai_group)
        
        # AI模型选择
        ai_layout.addWidget(QLabel("AI模型:"), 0, 0)
        self.ai_model_combo = QComboBox()
        # 初始时添加占位符，实际模型将在init_ai_client中加载
        self.ai_model_combo.addItems(["加载中..."])
        ai_layout.addWidget(self.ai_model_combo, 0, 1)
        
        # 连接测试按钮
        self.test_ai_button = QPushButton("测试AI连接")
        self.test_ai_button.clicked.connect(self.test_ai_connection)
        ai_layout.addWidget(self.test_ai_button, 0, 2)
        
        layout.addWidget(ai_group)
        
        # 知识库设置组
        kb_group = QGroupBox("📚 知识库设置")
        kb_layout = QVBoxLayout(kb_group)
        
        # 知识库状态
        kb_status_layout = QHBoxLayout()
        self.kb_status_label = QLabel("知识库状态: 未初始化")
        self.init_kb_button = QPushButton("初始化知识库")
        self.init_kb_button.clicked.connect(self.init_knowledge_base)
        
        kb_status_layout.addWidget(self.kb_status_label)
        kb_status_layout.addWidget(self.init_kb_button)
        kb_layout.addLayout(kb_status_layout)
        
        # 知识库管理按钮
        kb_management_layout = QHBoxLayout()
        self.kb_manage_button = QPushButton("🛠️ 打开知识库管理")
        self.kb_manage_button.clicked.connect(self.open_knowledge_management)
        self.kb_manage_button.setToolTip("打开知识库管理界面，用于管理知识库数据")
        
        kb_management_layout.addWidget(self.kb_manage_button)
        kb_management_layout.addStretch()  # 添加空白占位
        kb_layout.addLayout(kb_management_layout)
        
        layout.addWidget(kb_group)
        
        # 转换设置组
        convert_group = QGroupBox("🔄 转换设置")
        convert_layout = QGridLayout(convert_group)
        
        # HTML到XML转换模式
        convert_layout.addWidget(QLabel("HTML转XML模式:"), 0, 0)
        self.convert_mode_combo = QComboBox()
        self.convert_mode_combo.addItems([
            "自动选择 (优先简单转换器)",
            "强制AI转换 (保证最佳质量)",
            "仅简单转换器 (快速但质量有限)"
        ])
        self.convert_mode_combo.setCurrentIndex(1)  # 默认使用强制AI转换
        self.convert_mode_combo.setToolTip(
            "选择HTML到XML的转换方式：\n"
            "• 自动选择：优先使用简单转换器，失败时使用AI\n" 
            "• 强制AI转换：始终使用AI进行转换，保证最佳质量\n"
            "• 仅简单转换器：只使用基础转换器，速度快但可能质量有限"
        )
        convert_layout.addWidget(self.convert_mode_combo, 0, 1)
        
        layout.addWidget(convert_group)
        
        # 输出设置组
        output_group = QGroupBox("📁 输出设置")
        output_layout = QVBoxLayout(output_group)
        
        # 保存位置说明
        output_info = QLabel("处理后的文件将保存在原文件同目录下，文件名添加'_智能填充'后缀")
        output_info.setStyleSheet("color: #666;")
        output_layout.addWidget(output_info)
        
        layout.addWidget(output_group)
        
        # 添加弹簧
        layout.addStretch()
        
        self.tab_widget.addTab(settings_widget, "⚙️ 设置")
    
    def init_components(self):
        """初始化组件"""
        # 初始化知识库
        self.init_knowledge_base()
        
        # 初始化AI客户端
        self.init_ai_client()
    
    def init_knowledge_base(self):
        """初始化知识库"""
        try:
            if KnowledgeDatabase is None:
                self.kb_status_label.setText("知识库状态: ❌ 模块导入失败")
                return
                
            kb_data_dir = Path(__file__).parent / "kb_data"
            kb_data_dir.mkdir(exist_ok=True)
            
            self.kb_database = KnowledgeDatabase(str(kb_data_dir))
            self.kb_status_label.setText("知识库状态: ✅ 已初始化")
            print(f"✅ 知识库初始化成功: {kb_data_dir}")
            
        except Exception as e:
            error_msg = f"知识库状态: ❌ 初始化失败 - {str(e)}"
            self.kb_status_label.setText(error_msg)
            print(f"❌ 知识库初始化失败: {e}")
            QMessageBox.warning(self, "警告", f"知识库初始化失败: {e}")
    
    def open_knowledge_management(self):
        """打开知识库管理界面"""
        try:
            # 检查知识库是否已初始化
            if not self.kb_database:
                reply = QMessageBox.question(
                    self, "知识库未初始化", 
                    "知识库尚未初始化，是否现在初始化？",
                    QMessageBox.Yes | QMessageBox.No
                )
                if reply == QMessageBox.Yes:
                    self.init_knowledge_base()
                    if not self.kb_database:
                        QMessageBox.warning(self, "警告", "知识库初始化失败，无法打开管理界面")
                        return
                else:
                    return
            
            # 创建并显示知识库管理窗口
            # 确保使用相同的知识库数据目录
            kb_data_dir = Path(__file__).parent / "kb_data"
            self.kb_management_window = KnowledgeManagementGUI(str(kb_data_dir))
            
            # 显示窗口
            self.kb_management_window.show()
            
            print("✅ 知识库管理界面已打开")
            
        except Exception as e:
            error_msg = f"打开知识库管理界面失败: {str(e)}"
            print(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)
    
    def init_ai_client(self):
        """初始化AI客户端"""
        try:
            if UnifiedAIClient is None:
                print("❌ AI客户端模块导入失败")
                return
                
            config_file = Path(__file__).parent / "ai_models_config.json"
            
            if config_file.exists():
                self.ai_client = UnifiedAIClient(str(config_file))
                print(f"✅ AI客户端初始化成功: {config_file}")
                
                # 更新模型下拉列表
                self.update_model_combo()
            else:
                error_msg = f"AI配置文件不存在: {config_file}"
                print(f"❌ {error_msg}")
                QMessageBox.warning(self, "警告", error_msg)
            
        except Exception as e:
            error_msg = f"AI客户端初始化失败: {e}"
            print(f"❌ {error_msg}")
            QMessageBox.warning(self, "警告", error_msg)
    
    def update_model_combo(self):
        """更新模型选择下拉列表"""
        if not self.ai_client:
            return
        
        try:
            # 获取可用模型
            available_models = self.ai_client.get_available_models()
            
            # 清空并更新下拉列表
            self.ai_model_combo.clear()
            
            # 创建模型ID到显示名称的映射
            self.model_id_map = {}
            
            for model_id, description in available_models.items():
                display_name = description
                self.ai_model_combo.addItem(display_name)
                self.model_id_map[display_name] = model_id
            
            # 设置默认选择
            if available_models:
                default_model = self.ai_client.selected_model
                for display_name, model_id in self.model_id_map.items():
                    if model_id == default_model:
                        self.ai_model_combo.setCurrentText(display_name)
                        break
                        
        except Exception as e:
            print(f"更新模型列表失败: {e}")
            self.ai_model_combo.clear()
            self.ai_model_combo.addItem("模型加载失败")
    
    def select_docx_file(self):
        """选择DOCX文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择DOCX文件", "", "Word文档 (*.docx)"
        )
        
        if file_path:
            self.docx_file = file_path
            filename = os.path.basename(file_path)
            self.docx_label.setText(f"📄 DOCX文件: {filename}")
            
            # 启用提取表格按钮
            self.extract_tables_button.setEnabled(True)
            
            # 重置表格选择状态
            self.extracted_tables = []
            self.selected_table_indices = []
            self.table_list.clear()
            self.table_list.setVisible(False)
            self.select_all_button.setEnabled(False)
            self.clear_selection_button.setEnabled(False)
            self.table_status_label.setText("📝 请点击'提取表格列表'查看可用表格")
            
            # 检查是否可以开始处理
            if self.kb_database and self.ai_client:
                # 需要先提取和选择表格才能处理
                self.process_button.setEnabled(False)
                self.status_label.setText("📋 请先提取并选择要处理的表格")
            else:
                self.status_label.setText("⚠️ 请先初始化AI和知识库")
    
    def test_ai_connection(self):
        """测试AI连接"""
        if not self.ai_client:
            QMessageBox.warning(self, "警告", "AI客户端未初始化")
            return
        
        try:
            # 获取当前选择的模型显示名称
            selected_display_name = self.ai_model_combo.currentText()
            
            # 获取对应的模型ID
            if hasattr(self, 'model_id_map') and selected_display_name in self.model_id_map:
                model_id = self.model_id_map[selected_display_name]
            else:
                QMessageBox.warning(self, "警告", "无法找到对应的模型ID")
                return
            
            # 切换到选择的模型
            success = self.ai_client.switch_model(model_id)
            if not success:
                QMessageBox.warning(self, "失败", f"❌ 切换模型失败\n模型: {selected_display_name}")
                return
            
            # 测试连接
            test_messages = [{"role": "user", "content": "测试连接"}]
            response = self.ai_client.call_api(test_messages, max_tokens=10)
            
            if response:
                QMessageBox.information(self, "成功", f"✅ AI连接成功\n模型: {selected_display_name}")
            else:
                QMessageBox.warning(self, "失败", f"❌ AI连接失败\n模型: {selected_display_name}")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"测试连接时出错: {e}")
    
    def open_knowledge_management(self):
        """打开知识库管理界面"""
        try:
            if not self.kb_database:
                QMessageBox.warning(self, "警告", "知识库未初始化，请先初始化知识库")
                return
            
            # 创建或显示知识库管理窗口
            if self.kb_management_window is None or not hasattr(self.kb_management_window, 'isVisible'):
                # 导入KnowledgeManagementGUI
                try:
                    from kb_management import KnowledgeManagementGUI
                    # 传递知识库路径
                    kb_path = getattr(self.kb_database, 'base_path', 'kb_data')
                    self.kb_management_window = KnowledgeManagementGUI(kb_path)
                except ImportError as e:
                    QMessageBox.critical(self, "错误", f"无法导入知识库管理模块: {e}")
                    return
            
            # 显示窗口
            self.kb_management_window.show()
            self.kb_management_window.raise_()
            self.kb_management_window.activateWindow()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开知识库管理界面失败: {e}")
    
    def init_knowledge_base(self):
        """初始化知识库"""
        try:
            if KnowledgeDatabase is None:
                self.kb_status_label.setText("知识库状态: ❌ 模块导入失败")
                return
                
            # 初始化知识库
            kb_path = Path(__file__).parent / "kb_data"
            self.kb_database = KnowledgeDatabase(str(kb_path))
            
            # 检查知识库状态
            collections = self.kb_database.get_all_collections()
            collection_count = len(collections)
            
            self.kb_status_label.setText(f"知识库状态: ✅ 已初始化 ({collection_count}个集合)")
            print(f"✅ 知识库初始化成功: {kb_path} ({collection_count}个集合)")
            
        except Exception as e:
            error_msg = f"知识库初始化失败: {e}"
            self.kb_status_label.setText(f"知识库状态: ❌ {error_msg}")
            print(f"❌ {error_msg}")
            QMessageBox.warning(self, "警告", error_msg)
    
    def test_ai_connection(self):
        """测试AI连接"""
        try:
            if not self.ai_client:
                QMessageBox.warning(self, "警告", "AI客户端未初始化")
                return
            
            # 获取选中的模型
            selected_display_name = self.ai_model_combo.currentText()
            model_id = self.model_id_map.get(selected_display_name)
            
            if not model_id:
                QMessageBox.warning(self, "警告", "无法找到对应的模型ID")
                return
            
            # 切换到选择的模型
            success = self.ai_client.switch_model(model_id)
            if not success:
                QMessageBox.warning(self, "失败", f"❌ 切换模型失败\n模型: {selected_display_name}")
                return
            
            # 测试连接
            test_messages = [{"role": "user", "content": "测试连接"}]
            response = self.ai_client.call_api(test_messages, max_tokens=10)
            
            if response:
                QMessageBox.information(self, "成功", f"✅ AI连接成功\n模型: {selected_display_name}")
            else:
                QMessageBox.warning(self, "失败", f"❌ AI连接失败\n模型: {selected_display_name}")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"测试连接时出错: {e}")
    
    def start_processing(self):
        """开始处理"""
        if not self.docx_file:
            QMessageBox.warning(self, "警告", "请先选择DOCX文件")
            return
        
        if not self.kb_database:
            QMessageBox.warning(self, "警告", "知识库未初始化")
            return
        
        if not self.ai_client:
            QMessageBox.warning(self, "警告", "AI客户端未初始化")
            return
        
        # 选择保存位置
        original_filename = Path(self.docx_file).stem
        default_name = f"{original_filename}_智能填充.docx"
        
        output_path, _ = QFileDialog.getSaveFileName(
            self, 
            "选择处理结果保存位置", 
            str(Path(self.docx_file).parent / default_name),
            "Word文档 (*.docx)"
        )
        
        if not output_path:
            QMessageBox.information(self, "提示", "未选择保存位置，处理已取消")
            return
        
        # 检查是否有选中的表格
        if not self.selected_table_indices:
            reply = QMessageBox.question(
                self, "确认", 
                "没有选中任何表格。是否处理所有表格？",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
            # 如果选择处理所有表格，则不传递selected_tables参数
            selected_tables = None
        else:
            # 获取选中的表格
            selected_tables = self._get_selected_tables()
            if not selected_tables:
                QMessageBox.warning(self, "警告", "选中的表格无效，请重新选择")
                return
        
        # 切换到选择的AI模型
        try:
            print(f"正在切换AI模型: {self.ai_model_combo.currentText()}")
            selected_display_name = self.ai_model_combo.currentText()
            
            # 获取对应的模型ID
            if hasattr(self, 'model_id_map') and selected_display_name in self.model_id_map:
                model_id = self.model_id_map[selected_display_name]
                success = self.ai_client.switch_model(model_id)
                if not success:
                    QMessageBox.warning(self, "警告", f"切换AI模型失败: {selected_display_name}")
                    return
            else:
                QMessageBox.warning(self, "警告", f"无法找到模型ID: {selected_display_name}")
                return
        except Exception as e:
            QMessageBox.warning(self, "警告", f"切换AI模型失败: {e}")
            return
        
        # 禁用按钮，显示进度条
        self.process_button.setEnabled(False)
        self.extract_tables_button.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        # 启动处理线程
        convert_mode = self.convert_mode_combo.currentIndex()  # 获取转换模式
        
        self.processing_thread = ProcessingThread(
            self.docx_file, self.kb_database, self.ai_client, selected_tables, output_path, 
            convert_mode
        )
        
        # 连接信号
        self.processing_thread.progress_updated.connect(self.progress_bar.setValue)
        self.processing_thread.status_updated.connect(self.status_label.setText)
        self.processing_thread.stage_updated.connect(self.stage_label.setText)
        self.processing_thread.finished_signal.connect(self.on_processing_finished)
        self.processing_thread.error_signal.connect(self.on_processing_error)
        self.processing_thread.html_review_required.connect(self.on_html_review_required)  # 新增
        
        # 启动线程
        self.processing_thread.start()
    
    def on_processing_finished(self, results: dict):
        """处理完成"""
        self.results = results
        
        # 恢复UI
        self.process_button.setEnabled(True)
        self.extract_tables_button.setEnabled(True)
        self.progress_bar.setVisible(False)
        
        # 更新结果显示
        self.update_results_display()
        
        # 切换到结果选项卡
        self.tab_widget.setCurrentIndex(1)
        
        # 显示成功消息，包含时间统计
        timing_stats = results.get('timing_stats', {})
        total_time = timing_stats.get('total_time', 0)
        
        time_details = []
        if timing_stats.get('extraction_time'):
            time_details.append(f"表格提取: {timing_stats['extraction_time']:.2f}秒")
        if timing_stats.get('ai_filling_time'):
            time_details.append(f"AI填充: {timing_stats['ai_filling_time']:.2f}秒")
        if timing_stats.get('user_review_time'):
            time_details.append(f"用户检查: {timing_stats['user_review_time']:.2f}秒")
        if timing_stats.get('html_to_xml_time'):
            time_details.append(f"格式转换: {timing_stats['html_to_xml_time']:.2f}秒")
        if timing_stats.get('docx_modification_time'):
            time_details.append(f"文档修改: {timing_stats['docx_modification_time']:.2f}秒")
        
        time_breakdown = "\n".join(time_details) if time_details else "时间统计不可用"
        
        QMessageBox.information(
            self, "处理完成", 
            f"✅ 处理成功完成！\n\n"
            f"📊 处理统计：\n"
            f"• 处理表格数: {len(results['tables'])} 个\n"
            f"• 总耗时: {total_time:.2f}秒\n\n"
            f"⏱️ 时间分解：\n{time_breakdown}\n\n"
            f"📁 输出文件: {os.path.basename(results['output_file'])}"
        )
    
    def on_processing_error(self, error_msg: str):
        """处理错误"""
        # 恢复UI
        self.process_button.setEnabled(True)
        self.extract_tables_button.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText("❌ 处理失败")
        self.stage_label.setText("")
        
        # 显示错误消息
        QMessageBox.critical(self, "错误", f"处理失败: {error_msg}")
    
    def on_html_review_required(self, table_data: dict):
        """处理HTML检查请求"""
        try:
            # 保存原始HTML（如果还没有保存的话）
            if 'original_filled_html' not in table_data:
                table_data['original_filled_html'] = table_data.get('filled_html', '')
            
            # 获取原始HTML和AI填充的HTML
            original_html = table_data.get('original_html', '')
            ai_html = table_data.get('filled_html', '')
            
            # 创建新的HTML检查对话框
            dialog = HtmlReviewDialog(original_html, ai_html, self)
            dialog.setWindowTitle(f"表格 {table_data.get('index', 0) + 1} - AI填充结果审查")
            dialog.resize(1200, 800)  # 设置合适的对话框大小
            
            # 显示对话框
            result = dialog.exec_()
            
            if result == dialog.Accepted:
                # 用户确认，获取修改后的HTML
                modified_html = dialog.get_final_html()
                
                # 更新table_data中的HTML
                table_data['filled_html'] = modified_html
                
                # 通知处理线程继续
                self.processing_thread.user_confirm_html(modified_html)
                
            else:
                # 用户取消，停止处理
                reply = QMessageBox.question(self, "确认停止", 
                                           "确定要停止处理吗？当前进度将丢失。",
                                           QMessageBox.Yes | QMessageBox.No)
                
                if reply == QMessageBox.Yes:
                    self.processing_thread.terminate()
                    
                    # 恢复UI
                    self.process_button.setEnabled(True)
                    self.extract_tables_button.setEnabled(True)
                    self.progress_bar.setVisible(False)
                    self.stage_label.setText("处理已停止")
                    self.status_label.setText("就绪")
                else:
                    # 用户改变主意，重新显示对话框
                    self.on_html_review_required(table_data)
                self.status_label.setText("❌ 用户取消处理")
                self.stage_label.setText("")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"HTML检查对话框失败: {str(e)}")
            # 通知处理线程继续（使用原HTML）
            self.processing_thread.user_confirm_html(None)
    
    def update_results_display(self):
        """更新结果显示"""
        if not self.results:
            return
        
        # 更新概览
        tables_count = len(self.results['tables'])
        input_file = os.path.basename(self.results['original_file'])
        output_file = os.path.basename(self.results['output_file'])
        
        # 添加时间统计信息
        timing_stats = self.results.get('timing_stats', {})
        total_time = timing_stats.get('total_time', 0)
        
        time_info = ""
        if timing_stats:
            time_info = f"""
⏱️ 处理时间统计:
• 总耗时: {total_time:.2f}秒
• AI填充: {timing_stats.get('ai_filling_time', 0):.2f}秒
• 用户检查: {timing_stats.get('user_review_time', 0):.2f}秒
• 格式转换: {timing_stats.get('html_to_xml_time', 0):.2f}秒
• 文档修改: {timing_stats.get('docx_modification_time', 0):.2f}秒
"""
        
        overview_text = f"""
🎉 处理完成！

📄 输入文件: {input_file}
📊 处理表格: {tables_count} 个
📁 输出文件: {output_file}
{time_info}
✅ 所有表格已使用AI智能填充并成功替换
        """
        
        self.overview_label.setText(overview_text)
        
        # 更新表格列表
        self.tables_list.clear()
        
        for table in self.results['tables']:
            # 包含时间信息的表格条目
            timing = table.get('timing', {})
            total_time = timing.get('total_time', 0)
            item_text = f"表格 {table['index']} (已填充) - 耗时: {total_time:.2f}秒"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, table)
            self.tables_list.addItem(item)
        
        # 选择第一个表格
        if self.tables_list.count() > 0:
            self.tables_list.setCurrentRow(0)
            self.on_table_selected(self.tables_list.item(0))
    
    def on_table_selected(self, item: QListWidgetItem):
        """选择表格"""
        table_data = item.data(Qt.UserRole)
        
        # 显示HTML预览（优先显示填充HTML，如果没有则显示原始HTML）
        html_content = table_data.get('filled_html', table_data.get('original_html', ''))
        self._set_html_content(self.html_preview_display, html_content, "表格HTML预览")
        self.new_xml_display.setPlainText(table_data['new_xml'])
        
        # 显示时间统计
        timing = table_data.get('timing', {})
        if timing:
            timing_text = f"""
📊 表格 {table_data['index']} 处理时间统计

⏱️ 总处理时间: {timing.get('total_time', 0):.3f}秒

🔍 详细时间分解:
• AI 分析填充: {timing.get('ai_time', 0):.3f}秒
• 用户检查确认: {timing.get('review_time', 0):.3f}秒  
• HTML到XML转换: {timing.get('conversion_time', 0):.3f}秒

📈 处理效率分析:
• AI处理占比: {(timing.get('ai_time', 0) / timing.get('total_time', 1) * 100):.1f}%
• 用户检查占比: {(timing.get('review_time', 0) / timing.get('total_time', 1) * 100):.1f}%
• 格式转换占比: {(timing.get('conversion_time', 0) / timing.get('total_time', 1) * 100):.1f}%

📅 处理时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timing.get('start_time', 0)))}
            """.strip()
        else:
            timing_text = "该表格的时间统计信息不可用"
        
        self.timing_display.setPlainText(timing_text)
    
    def extract_tables_preview(self):
        """提取表格列表进行预览"""
        if not self.docx_file:
            QMessageBox.warning(self, "错误", "请先选择DOCX文件")
            return
        
        try:
            # 显示进度
            self.table_status_label.setText("🔄 正在提取表格...")
            QApplication.processEvents()
            
            # 提取表格
            extractor = DocxTableExtractor()
            self.extracted_tables = extractor.extract_tables_from_docx(self.docx_file)
            
            if not self.extracted_tables:
                QMessageBox.information(self, "信息", "文档中未找到表格")
                self.table_status_label.setText("❌ 文档中未找到表格")
                return
            
            # 清空并填充表格列表
            self.table_list.clear()
            
            for i, table in enumerate(self.extracted_tables):
                # 尝试从HTML中提取表格预览信息
                preview_text = self._get_table_preview(table, i)
                
                item = QListWidgetItem(preview_text)
                item.setData(Qt.UserRole, i)  # 存储表格索引
                self.table_list.addItem(item)
            
            # 显示表格列表和按钮
            self.table_list.setVisible(True)
            self.select_all_button.setEnabled(True)
            self.clear_selection_button.setEnabled(True)
            
            # 默认选择所有表格
            self.select_all_tables()
            
            self.table_status_label.setText(f"✅ 提取到 {len(self.extracted_tables)} 个表格，请选择要处理的表格")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"提取表格时出错：{str(e)}")
            self.table_status_label.setText("❌ 提取表格失败")
    
    def _get_table_preview(self, table: Dict, index: int) -> str:
        """获取表格预览文本"""
        try:
            # 从HTML中提取表格信息
            html_content = table.get('html_content', '')
            
            # 使用BeautifulSoup解析HTML
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 找到表格
            table_elem = soup.find('table')
            if not table_elem:
                return f"表格 {index + 1}: 无法解析表格内容"
            
            # 获取表格尺寸
            rows = table_elem.find_all('tr')
            if not rows:
                return f"表格 {index + 1}: 空表格"
            
            # 计算列数（考虑colspan）
            max_cols = 0
            for row in rows:
                cols = 0
                for cell in row.find_all(['td', 'th']):
                    colspan = int(cell.get('colspan', 1))
                    cols += colspan
                max_cols = max(max_cols, cols)
            
            # 获取第一行内容作为预览
            first_row = rows[0]
            cells = first_row.find_all(['td', 'th'])
            preview_cells = []
            
            for cell in cells[:3]:  # 只显示前3个单元格
                text = cell.get_text(strip=True)
                if text:
                    preview_cells.append(text[:15] + ("..." if len(text) > 15 else ""))
                else:
                    preview_cells.append("[空]")
            
            preview = " | ".join(preview_cells)
            if len(cells) > 3:
                preview += " | ..."
            
            return f"表格 {index + 1} ({len(rows)}行×{max_cols}列): {preview}"
            
        except Exception as e:
            return f"表格 {index + 1}: 预览失败 ({str(e)})"
    
    def select_all_tables(self):
        """选择所有表格"""
        for i in range(self.table_list.count()):
            item = self.table_list.item(i)
            item.setSelected(True)
        
        self._update_selection_status()
    
    def clear_table_selection(self):
        """清空表格选择"""
        self.table_list.clearSelection()
        self._update_selection_status()
    
    def _update_selection_status(self):
        """更新选择状态"""
        selected_items = self.table_list.selectedItems()
        selected_count = len(selected_items)
        total_count = self.table_list.count()
        
        # 更新选中的表格索引列表
        self.selected_table_indices = []
        for item in selected_items:
            table_index = item.data(Qt.UserRole)
            self.selected_table_indices.append(table_index)
        
        # 更新状态显示
        if selected_count == 0:
            self.table_status_label.setText("⚠️ 请选择至少一个表格进行处理")
            self.process_button.setEnabled(False)
        else:
            self.table_status_label.setText(f"✅ 已选择 {selected_count}/{total_count} 个表格")
            
            # 检查是否可以开始处理
            if self.kb_database and self.ai_client and self.docx_file:
                self.process_button.setEnabled(True)
                self.status_label.setText("✅ 准备就绪，可以开始处理选中的表格")
            else:
                self.process_button.setEnabled(False)
    
    def _get_selected_tables(self) -> List[Dict]:
        """获取选中的表格列表"""
        selected_tables = []
        for index in self.selected_table_indices:
            if 0 <= index < len(self.extracted_tables):
                selected_tables.append(self.extracted_tables[index])
        return selected_tables
    
    def _set_html_content(self, widget, html_content: str, title: str = "HTML内容"):
        """设置HTML内容到显示控件"""
        # 使用WebEngineView显示HTML
        full_html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{title}</title>
    <style>
        body {{
            font-family: "Microsoft YaHei", "Segoe UI", Arial, sans-serif;
            margin: 20px;
            background-color: #fafafa;
        }}
        table {{
            border-collapse: collapse;
            width: 100%;
            margin: 10px 0;
            background-color: white;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        table, th, td {{
            border: 1px solid #ddd;
        }}
        th, td {{
            padding: 8px 12px;
            text-align: left;
            vertical-align: top;
        }}
        th {{
            background-color: #f2f2f2;
            font-weight: bold;
        }}
        tr:nth-child(even) {{
            background-color: #f9f9f9;
        }}
        tr:hover {{
            background-color: #f5f5f5;
        }}
        .empty-cell {{
            background-color: #fff3cd;
            color: #856404;
            font-style: italic;
        }}
        .docx-table {{
            border: 2px solid #007bff;
        }}
        .docx-table th {{
            background-color: #e3f2fd;
        }}
    </style>
</head>
<body>
    <h3>{title}</h3>
    {html_content}
</body>
</html>
"""
        widget.setHtml(full_html)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    
    # 设置应用信息
    app.setApplicationName("DOCX智能处理器")
    app.setApplicationVersion("1.0")
    
    # 创建主窗口
    window = DocxSmartProcessor()
    window.show()
    
    # 运行应用
    sys.exit(app.exec_())
