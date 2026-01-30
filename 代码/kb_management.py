"""
知识库管理界面 - 支持多维表格数据管理
与新的AI系统集成，提供用户友好的知识库操作界面
"""

import sys
import json
import os
import subprocess
import tempfile
from typing import Dict, List, Optional
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QGridLayout, QLabel, QLineEdit, 
                             QPushButton, QTreeWidget, QTreeWidgetItem, 
                             QComboBox, QTextEdit, QMessageBox, QInputDialog,
                             QGroupBox, QSplitter, QTableWidget, QTableWidgetItem,
                             QHeaderView, QAbstractItemView, QFormLayout,
                             QDialog, QDialogButtonBox, QFileDialog, QCheckBox,
                             QScrollArea, QProgressBar)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont

from knowledge_base import KnowledgeDatabase
from unified_ai_client import UnifiedAIClient


class DocxAnalysisThread(QThread):
    """DOCX文档分析线程"""
    progress_update = pyqtSignal(int)
    status_update = pyqtSignal(str)
    analysis_complete = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, docx_path: str, selected_tables: List[int], collection_name: str, kb: KnowledgeDatabase):
        super().__init__()
        self.docx_path = docx_path
        self.selected_tables = selected_tables
        self.collection_name = collection_name
        self.kb = kb
        # 初始化AI客户端并设置为qwen-plus模型
        self.ai_client = UnifiedAIClient("ai_models_config.json", "qwen-plus")
        print(f"🤖 DOCX分析使用模型: {self.ai_client.selected_model}")
    
    def run(self):
        """执行DOCX分析"""
        try:
            self.status_update.emit("正在提取HTML内容...")
            self.progress_update.emit(20)
            
            # 使用Node.js脚本提取HTML
            html_content = self._extract_html_from_docx()
            
            self.status_update.emit("正在解析表格...")
            self.progress_update.emit(40)
            
            # 解析HTML中的表格
            tables = self._parse_html_tables(html_content)
            
            self.status_update.emit("正在AI分析字段信息...")
            self.progress_update.emit(60)
            
            # 分析选中的表格
            analyzed_data = {}
            for table_idx in self.selected_tables:
                if table_idx < len(tables):
                    table_html = tables[table_idx]
                    field_data = self._analyze_table_with_ai(table_html)
                    if field_data:
                        # 处理不同类型的返回数据
                        if isinstance(field_data, list):
                            # 如果返回的是列表（数组），将其存储为特殊键
                            analyzed_data[f"table_{table_idx}_data"] = field_data
                            print(f"📋 表格 {table_idx} 返回数组数据，包含 {len(field_data)} 个记录")
                        elif isinstance(field_data, dict):
                            # 如果返回的是字典，直接更新
                            analyzed_data.update(field_data)
                            print(f"📋 表格 {table_idx} 返回字典数据，包含 {len(field_data)} 个字段")
                        else:
                            print(f"⚠️  表格 {table_idx} 返回了未知类型的数据: {type(field_data)}")
            
            self.status_update.emit("正在保存到知识库...")
            self.progress_update.emit(80)
            
            # 保存到知识库
            self._save_to_knowledge_base(analyzed_data)
            
            self.progress_update.emit(100)
            self.status_update.emit("分析完成！")
            self.analysis_complete.emit(analyzed_data)
            
        except Exception as e:
            self.error_occurred.emit(f"分析失败: {str(e)}")
    
    def _extract_html_from_docx(self) -> str:
        """使用Node.js脚本提取HTML"""
        try:
            # 创建临时HTML文件
            with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as temp_html:
                temp_html_path = temp_html.name
            
            # 调用Node.js转换器
            js_converter_path = os.path.join(os.path.dirname(__file__), 'docx_to_html_converter.js')
            
            result = subprocess.run([
                'node', js_converter_path, self.docx_path, temp_html_path
            ], capture_output=True, text=True, encoding='utf-8')
            
            if result.returncode != 0:
                raise Exception(f"Node.js转换失败: {result.stderr}")
            
            # 读取转换后的HTML
            with open(temp_html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # 清理临时文件
            os.unlink(temp_html_path)
            
            return html_content
            
        except Exception as e:
            raise Exception(f"HTML提取失败: {str(e)}")
    
    def _parse_html_tables(self, html_content: str) -> List[str]:
        """解析HTML中的表格"""
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(html_content, 'html.parser')
            tables = soup.find_all('table')
            
            table_htmls = []
            for table in tables:
                table_htmls.append(str(table))
            
            return table_htmls
            
        except Exception as e:
            raise Exception(f"表格解析失败: {str(e)}")
    
    def _analyze_table_with_ai(self, table_html: str) -> Dict[str, str]:
        """使用AI分析表格字段和信息"""
        try:
            prompt = f"""
请分析以下HTML表格，提取其中的字段名称和对应的信息值，以JSON字典格式返回。

要求：
1. 识别表格中的字段名（通常在第一行或第一列）
2. 提取对应的字段值
3. 返回格式：{{"字段名1": "值1", "字段名2": "值2", ...}}
4. 只返回JSON，不要其他解释文字
5. 如果某个字段没有值，用空字符串""表示

HTML表格：
{table_html}

请返回JSON格式的字段信息：
"""
            
            messages = [
                {"role": "system", "content": "你是一个专业的表格数据分析专家，专门从HTML表格中提取结构化数据。"},
                {"role": "user", "content": prompt}
            ]
            
            response = self.ai_client.call_api(messages, max_tokens=4096)
            
            if response:
                # 尝试解析JSON响应
                try:
                    # 提取JSON部分（支持对象和数组）
                    import re
                    
                    # 先尝试匹配JSON数组
                    json_array_match = re.search(r'\[.*\]', response, re.DOTALL)
                    if json_array_match:
                        json_str = json_array_match.group(0)
                        field_data = json.loads(json_str)
                        print(f"✅ 成功解析JSON数组，包含 {len(field_data)} 个元素")
                        return field_data
                    
                    # 如果没有数组，尝试匹配JSON对象
                    json_object_match = re.search(r'\{.*\}', response, re.DOTALL)
                    if json_object_match:
                        json_str = json_object_match.group(0)
                        field_data = json.loads(json_str)
                        print(f"✅ 成功解析JSON对象")
                        return field_data
                    
                    # 如果都没有找到，尝试整个响应
                    cleaned_response = response.strip()
                    field_data = json.loads(cleaned_response)
                    print(f"✅ 直接解析整个响应成功")
                    return field_data
                    
                except json.JSONDecodeError as e:
                    print(f"JSON解析失败: {e}, 响应内容: {response}")
                    # 尝试修复常见的JSON问题
                    try:
                        # 移除可能的额外字符和换行
                        cleaned = response.strip()
                        
                        # 如果是JSON数组，找到最后一个]并截断
                        if cleaned.startswith('['):
                            last_bracket = cleaned.rfind(']')
                            if last_bracket != -1:
                                clean_json = cleaned[:last_bracket + 1]
                                field_data = json.loads(clean_json)
                                print(f"✅ 修复JSON数组后解析成功，包含 {len(field_data)} 个元素")
                                return field_data
                        
                        # 如果是JSON对象，找到最后一个}并截断
                        elif cleaned.startswith('{'):
                            last_brace = cleaned.rfind('}')
                            if last_brace != -1:
                                clean_json = cleaned[:last_brace + 1]
                                field_data = json.loads(clean_json)
                                print(f"✅ 修复JSON对象后解析成功")
                                return field_data
                                
                    except json.JSONDecodeError as e2:
                        print(f"修复尝试失败: {e2}")
                    
                    return {}
            
            return {}
            
        except Exception as e:
            print(f"AI分析表格失败: {str(e)}")
            return {}
    
    def _save_to_knowledge_base(self, analyzed_data: Dict):
        """保存分析结果到知识库"""
        try:
            if not analyzed_data:
                return
            
            # 检查是否包含表格数组数据
            table_data_keys = [key for key in analyzed_data.keys() if key.startswith("table_") and key.endswith("_data")]
            
            if table_data_keys:
                # 处理表格数组数据
                for table_key in table_data_keys:
                    value = analyzed_data[table_key]
                    if isinstance(value, list):
                        print(f"🔄 处理表格数据: {table_key}, 包含 {len(value)} 条记录")
                        
                        if value and isinstance(value[0], dict):
                            # 获取字段名（从第一条记录的键）
                            fields = list(value[0].keys())
                            
                            # 创建集合模式
                            schema = {field: "text" for field in fields}
                            
                            # 检查集合是否存在，如果不存在则创建
                            collections = self.kb.get_all_collections()
                            if self.collection_name not in collections:
                                self.kb.create_collection(
                                    collection_name=self.collection_name,
                                    schema=schema,
                                    description=f"从DOCX文档自动提取的数据"
                                )
                            
                            # 添加每条记录
                            for i, record in enumerate(value):
                                if isinstance(record, dict):
                                    # 确保记录包含所有字段
                                    complete_record = {}
                                    for field in fields:
                                        complete_record[field] = record.get(field, "")
                                    
                                    self.kb.add_record(self.collection_name, complete_record)
                                    print(f"✅ 添加记录 {i+1}: {list(complete_record.values())[:3]}...")
                                else:
                                    print(f"⚠️  跳过非字典记录: {record}")
            
            else:
                # 处理单个字典记录（所有非table_*_data的键都是字段）
                # 检查是否所有值都是字符串（表示这是一条记录的字段）
                if analyzed_data and all(isinstance(v, str) for v in analyzed_data.values()):
                    print(f"🔄 处理单条记录数据，包含 {len(analyzed_data)} 个字段")
                    
                    # 创建集合模式
                    schema = {field: "text" for field in analyzed_data.keys()}
                    
                    # 检查集合是否存在，如果不存在则创建
                    collections = self.kb.get_all_collections()
                    if self.collection_name not in collections:
                        self.kb.create_collection(
                            collection_name=self.collection_name,
                            schema=schema,
                            description=f"从DOCX文档自动提取的数据"
                        )
                    
                    # 添加记录
                    self.kb.add_record(self.collection_name, analyzed_data)
                    print(f"✅ 添加单条记录: {list(analyzed_data.values())[:3]}...")
                
                else:
                    # 处理混合类型数据，逐个检查
                    for key, value in analyzed_data.items():
                        if isinstance(value, dict):
                            print(f"🔄 处理嵌套字典数据: {key}")
                            
                            # 创建集合模式
                            schema = {field: "text" for field in value.keys()}
                            
                            # 检查集合是否存在，如果不存在则创建
                            collections = self.kb.get_all_collections()
                            if self.collection_name not in collections:
                                self.kb.create_collection(
                                    collection_name=self.collection_name,
                                    schema=schema,
                                    description=f"从DOCX文档自动提取的数据"
                                )
                            
                            # 添加记录
                            self.kb.add_record(self.collection_name, value)
                            print(f"✅ 添加嵌套字典记录: {list(value.values())[:3]}...")
                        
                        else:
                            print(f"⚠️  跳过非字典数据: {key} -> {type(value)}")
            
        except Exception as e:
            print(f"❌ 保存到知识库失败: {str(e)}")
            raise Exception(f"保存到知识库失败: {str(e)}")


class DocxAnalysisDialog(QDialog):
    """DOCX文档分析对话框"""
    
    def __init__(self, kb: KnowledgeDatabase, parent=None):
        super().__init__(parent)
        self.kb = kb
        self.docx_path = None
        self.html_content = None
        self.tables = []
        self.selected_tables = []
        
        self.setWindowTitle("DOCX文档分析")
        self.setModal(True)
        self.resize(800, 600)
        
        self.setup_ui()
    
    def setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        
        # 文件选择
        file_group = QGroupBox("文档选择")
        file_layout = QVBoxLayout(file_group)
        
        file_btn_layout = QHBoxLayout()
        self.file_path_edit = QLineEdit()
        self.file_path_edit.setPlaceholderText("请选择DOCX文档...")
        self.file_path_edit.setReadOnly(True)
        
        select_file_btn = QPushButton("选择文件")
        select_file_btn.clicked.connect(self.select_docx_file)
        
        preview_btn = QPushButton("预览表格")
        preview_btn.clicked.connect(self.preview_tables)
        
        file_btn_layout.addWidget(self.file_path_edit)
        file_btn_layout.addWidget(select_file_btn)
        file_btn_layout.addWidget(preview_btn)
        file_layout.addLayout(file_btn_layout)
        
        layout.addWidget(file_group)
        
        # 表格选择
        table_group = QGroupBox("表格选择")
        table_layout = QVBoxLayout(table_group)
        
        table_info_label = QLabel("选择要分析的表格：")
        table_layout.addWidget(table_info_label)
        
        # 滚动区域用于显示表格选择
        scroll_area = QScrollArea()
        scroll_widget = QWidget()
        self.table_checkboxes_layout = QVBoxLayout(scroll_widget)
        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        scroll_area.setMaximumHeight(200)
        
        table_layout.addWidget(scroll_area)
        layout.addWidget(table_group)
        
        # 知识库设置
        kb_group = QGroupBox("知识库设置")
        kb_layout = QFormLayout(kb_group)
        
        self.collection_name_edit = QLineEdit()
        self.collection_name_edit.setPlaceholderText("例如：员工信息表")
        kb_layout.addRow("知识库名称*:", self.collection_name_edit)
        
        layout.addWidget(kb_group)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel("")
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        self.analyze_btn = QPushButton("开始分析")
        self.analyze_btn.clicked.connect(self.start_analysis)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        
        button_layout.addWidget(self.analyze_btn)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
    
    def select_docx_file(self):
        """选择DOCX文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择DOCX文档", "", "Word文档 (*.docx)"
        )
        
        if file_path:
            self.docx_path = file_path
            self.file_path_edit.setText(file_path)
    
    def preview_tables(self):
        """预览表格"""
        if not self.docx_path:
            QMessageBox.warning(self, "警告", "请先选择DOCX文档！")
            return
        
        try:
            # 提取HTML
            self.status_label.setText("正在提取HTML内容...")
            self.status_label.setVisible(True)
            
            html_content = self._extract_html_from_docx()
            tables = self._parse_html_tables(html_content)
            
            self.tables = tables
            self._update_table_checkboxes(tables)
            
            self.status_label.setText(f"找到 {len(tables)} 个表格")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"预览失败: {str(e)}")
            self.status_label.setVisible(False)
    
    def _extract_html_from_docx(self) -> str:
        """提取HTML内容"""
        # 创建临时HTML文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as temp_html:
            temp_html_path = temp_html.name
        
        # 调用Node.js转换器
        js_converter_path = os.path.join(os.path.dirname(__file__), 'docx_to_html_converter.js')
        
        result = subprocess.run([
            'node', js_converter_path, self.docx_path, temp_html_path
        ], capture_output=True, text=True, encoding='utf-8')
        
        if result.returncode != 0:
            raise Exception(f"Node.js转换失败: {result.stderr}")
        
        # 读取转换后的HTML
        with open(temp_html_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        # 清理临时文件
        os.unlink(temp_html_path)
        
        return html_content
    
    def _parse_html_tables(self, html_content: str) -> List[str]:
        """解析HTML中的表格"""
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(html_content, 'html.parser')
            tables = soup.find_all('table')
            
            table_htmls = []
            for table in tables:
                table_htmls.append(str(table))
            
            return table_htmls
            
        except ImportError:
            raise Exception("需要安装 beautifulsoup4: pip install beautifulsoup4")
        except Exception as e:
            raise Exception(f"表格解析失败: {str(e)}")
    
    def _update_table_checkboxes(self, tables: List[str]):
        """更新表格选择复选框"""
        # 清除现有的复选框
        for i in reversed(range(self.table_checkboxes_layout.count())): 
            self.table_checkboxes_layout.itemAt(i).widget().setParent(None)
        
        # 添加新的复选框
        for i, table_html in enumerate(tables):
            # 提取表格预览文本
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(table_html, 'html.parser')
                # 获取前几行文本作为预览
                rows = soup.find_all('tr')[:3]  # 只取前3行
                preview_text = ""
                for row in rows:
                    cells = row.find_all(['td', 'th'])
                    row_text = " | ".join([cell.get_text().strip() for cell in cells[:4]])  # 只取前4列
                    if len(row_text) > 50:
                        row_text = row_text[:50] + "..."
                    preview_text += row_text + "\n"
                
                checkbox = QCheckBox(f"表格 {i+1}: {preview_text.strip()}")
                self.table_checkboxes_layout.addWidget(checkbox)
                
            except Exception as e:
                checkbox = QCheckBox(f"表格 {i+1}: (预览失败)")
                self.table_checkboxes_layout.addWidget(checkbox)
    
    def start_analysis(self):
        """开始分析"""
        # 验证输入
        if not self.docx_path:
            QMessageBox.warning(self, "警告", "请先选择DOCX文档！")
            return
        
        collection_name = self.collection_name_edit.text().strip()
        if not collection_name:
            QMessageBox.warning(self, "警告", "请输入知识库名称！")
            return
        
        # 获取选中的表格
        selected_tables = []
        for i in range(self.table_checkboxes_layout.count()):
            checkbox = self.table_checkboxes_layout.itemAt(i).widget()
            if checkbox.isChecked():
                selected_tables.append(i)
        
        if not selected_tables:
            QMessageBox.warning(self, "警告", "请至少选择一个表格！")
            return
        
        # 开始分析
        self.analyze_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setVisible(True)
        
        # 启动分析线程
        self.analysis_thread = DocxAnalysisThread(
            self.docx_path, selected_tables, collection_name, self.kb
        )
        
        self.analysis_thread.progress_update.connect(self.progress_bar.setValue)
        self.analysis_thread.status_update.connect(self.status_label.setText)
        self.analysis_thread.analysis_complete.connect(self.on_analysis_complete)
        self.analysis_thread.error_occurred.connect(self.on_analysis_error)
        
        self.analysis_thread.start()
    
    def on_analysis_complete(self, analyzed_data: Dict[str, str]):
        """分析完成"""
        self.analyze_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setVisible(False)
        
        # 显示结果
        result_text = "分析完成！提取到以下字段信息：\n\n"
        for field, value in analyzed_data.items():
            result_text += f"• {field}: {value}\n"
        
        QMessageBox.information(self, "分析完成", result_text)
        self.accept()
    
    def on_analysis_error(self, error_msg: str):
        """分析错误"""
        self.analyze_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setVisible(False)
        
        QMessageBox.critical(self, "分析失败", error_msg)


class CreateCollectionDialog(QDialog):
    """创建新集合的对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("创建新的知识库集合")
        self.setModal(True)
        self.resize(400, 300)
        
        layout = QVBoxLayout(self)
        
        # 基本信息
        form_layout = QFormLayout()
        
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如: 学生信息")
        form_layout.addRow("集合名称*:", self.name_edit)
        
        self.description_edit = QTextEdit()
        self.description_edit.setMaximumHeight(80)
        self.description_edit.setPlaceholderText("描述这个集合的用途...")
        form_layout.addRow("描述:", self.description_edit)
        
        layout.addLayout(form_layout)
        
        # 字段定义
        fields_group = QGroupBox("字段定义")
        fields_layout = QVBoxLayout(fields_group)
        
        self.fields_edit = QTextEdit()
        self.fields_edit.setMaximumHeight(120)
        self.fields_edit.setPlaceholderText("每行输入一个字段名，例如:\\n姓名\\n专业\\n学位\\n导师\\n学院")
        fields_layout.addWidget(self.fields_edit)
        
        # 预设模板按钮
        template_layout = QHBoxLayout()
        student_btn = QPushButton("学生信息模板")
        student_btn.clicked.connect(self._load_student_template)
        teacher_btn = QPushButton("教师信息模板")  
        teacher_btn.clicked.connect(self._load_teacher_template)
        project_btn = QPushButton("项目信息模板")
        project_btn.clicked.connect(self._load_project_template)
        
        template_layout.addWidget(student_btn)
        template_layout.addWidget(teacher_btn)
        template_layout.addWidget(project_btn)
        template_layout.addStretch()
        
        fields_layout.addLayout(template_layout)
        layout.addWidget(fields_group)
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def _load_student_template(self):
        """加载学生信息模板"""
        template = "姓名\\n学号\\n专业\\n学位\\n年级\\n导师\\n学院\\n联系方式"
        self.fields_edit.setPlainText(template)
        if not self.name_edit.text():
            self.name_edit.setText("学生信息")
        self.description_edit.setPlainText("学生基本信息管理")
    
    def _load_teacher_template(self):
        """加载教师信息模板"""
        template = "姓名\\n工号\\n职称\\n学院\\n研究方向\\n联系方式\\n办公室"
        self.fields_edit.setPlainText(template)
        if not self.name_edit.text():
            self.name_edit.setText("教师信息")
        self.description_edit.setPlainText("教师基本信息管理")
    
    def _load_project_template(self):
        """加载项目信息模板"""
        template = "项目名称\\n项目编号\\n负责人\\n开始时间\\n结束时间\\n预算\\n状态\\n描述"
        self.fields_edit.setPlainText(template)
        if not self.name_edit.text():
            self.name_edit.setText("项目信息")
        self.description_edit.setPlainText("项目管理信息")
    
    def get_collection_data(self):
        """获取集合数据"""
        name = self.name_edit.text().strip()
        if not name:
            return None
            
        description = self.description_edit.toPlainText().strip()
        fields_text = self.fields_edit.toPlainText().strip()
        fields = [f.strip() for f in fields_text.split('\\n') if f.strip()]
        
        if not fields:
            return None
            
        return {
            'name': name,
            'description': description,
            'fields': fields
        }


class AddRecordDialog(QDialog):
    """添加记录的对话框"""
    
    def __init__(self, collection_name: str, fields: List[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"添加记录到 [{collection_name}]")
        self.setModal(True)
        self.resize(500, 400)
        
        self.fields = fields
        self.field_editors = {}
        
        layout = QVBoxLayout(self)
        
        # 标题
        title_label = QLabel(f"集合: {collection_name}")
        title_label.setFont(QFont("", 12, QFont.Bold))
        layout.addWidget(title_label)
        
        # 字段输入
        form_layout = QFormLayout()
        
        for field in fields:
            editor = QLineEdit()
            editor.setPlaceholderText(f"请输入{field}...")
            self.field_editors[field] = editor
            form_layout.addRow(f"{field}:", editor)
        
        layout.addLayout(form_layout)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(self._clear_fields)
        
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        
        button_layout.addWidget(clear_btn)
        button_layout.addStretch()
        button_layout.addWidget(button_box)
        
        layout.addLayout(button_layout)
        
        # 设置第一个字段焦点
        if fields:
            self.field_editors[fields[0]].setFocus()
    
    def _clear_fields(self):
        """清空所有字段"""
        for editor in self.field_editors.values():
            editor.clear()
    
    def get_record_data(self):
        """获取记录数据"""
        data = {}
        for field, editor in self.field_editors.items():
            value = editor.text().strip()
            data[field] = value
        
        # 检查是否有必填字段（至少第一个字段要填写）
        if self.fields and not data.get(self.fields[0]):
            return None
            
        return data


class EditRecordDialog(QDialog):
    """编辑记录的对话框"""
    
    def __init__(self, collection_name: str, fields: List[str], record_data: dict, record_index: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"编辑记录 - [{collection_name}]")
        self.setModal(True)
        self.resize(500, 400)
        
        self.fields = fields
        self.record_data = record_data
        self.record_index = record_index
        self.field_editors = {}
        
        layout = QVBoxLayout(self)
        
        # 标题
        title_label = QLabel(f"编辑集合 '{collection_name}' 中的记录")
        title_label.setFont(QFont("", 12, QFont.Bold))
        layout.addWidget(title_label)
        
        # 显示记录索引信息
        index_label = QLabel(f"记录编号: {record_index + 1}")
        index_label.setStyleSheet("color: #666; font-size: 10px;")
        layout.addWidget(index_label)
        
        # 字段输入
        form_layout = QFormLayout()
        
        for field in fields:
            editor = QLineEdit()
            editor.setPlaceholderText(f"请输入{field}...")
            # 填入现有数据
            existing_value = record_data.get(field, "")
            editor.setText(str(existing_value))
            self.field_editors[field] = editor
            form_layout.addRow(f"{field}:", editor)
        
        layout.addLayout(form_layout)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(self._clear_fields)
        
        restore_btn = QPushButton("恢复原值")
        restore_btn.clicked.connect(self._restore_fields)
        
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        
        button_layout.addWidget(clear_btn)
        button_layout.addWidget(restore_btn)
        button_layout.addStretch()
        button_layout.addWidget(button_box)
        
        layout.addLayout(button_layout)
        
        # 设置第一个字段焦点
        if fields:
            self.field_editors[fields[0]].setFocus()
            self.field_editors[fields[0]].selectAll()
    
    def _clear_fields(self):
        """清空所有字段"""
        for editor in self.field_editors.values():
            editor.clear()
    
    def _restore_fields(self):
        """恢复字段的原始值"""
        for field, editor in self.field_editors.items():
            original_value = self.record_data.get(field, "")
            editor.setText(str(original_value))
    
    def get_record_data(self):
        """获取修改后的记录数据"""
        data = {}
        for field, editor in self.field_editors.items():
            value = editor.text().strip()
            data[field] = value
        
        # 检查是否有必填字段（至少第一个字段要填写）
        if self.fields and not data.get(self.fields[0]):
            return None
            
        return data


class KnowledgeManagementGUI(QMainWindow):
    """知识库管理主界面"""
    
    def __init__(self, kb_path: str = "kb_data"):
        super().__init__()
        self.setWindowTitle("知识库管理系统")
        self.setGeometry(200, 200, 1000, 700)
        
        # 初始化知识库，使用传入的路径
        self.kb = KnowledgeDatabase(kb_path)
        print(f"📚 知识库管理界面初始化，数据路径: {kb_path}")
        
        # 设置UI
        self.setup_ui()
        
        # 加载数据
        self.refresh_collections()
    
    def get_collection_fields(self, collection_name: str) -> List[str]:
        """
        获取集合的字段列表
        Args:
            collection_name: 集合名称
        Returns:
            List[str]: 字段列表
        """
        collections = self.kb.get_all_collections()
        collection_info = collections.get(collection_name, {})
        
        # 首先尝试从schema字段获取
        schema = collection_info.get('schema', {})
        if isinstance(schema, dict) and schema:
            return list(schema.keys())
        
        # 如果元数据中没有，尝试从schema文件获取
        schema_file_info = self.kb.get_collection_schema(collection_name)
        if schema_file_info and 'fields' in schema_file_info:
            return schema_file_info['fields']
        
        # 最后尝试旧的fields字段（向后兼容）
        return collection_info.get('fields', [])
    
    def setup_ui(self):
        """设置用户界面"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QHBoxLayout(central_widget)
        
        # 左侧面板 - 集合管理
        left_panel = self._create_collections_panel()
        layout.addWidget(left_panel, 1)
        
        # 右侧面板 - 记录管理
        right_panel = self._create_records_panel()
        layout.addWidget(right_panel, 2)
        
        # 状态栏
        self.statusBar().showMessage("知识库管理系统已启动")
    
    def _create_collections_panel(self):
        """创建集合管理面板"""
        panel = QGroupBox("知识库集合")
        layout = QVBoxLayout(panel)
        
        # 操作按钮
        btn_layout = QHBoxLayout()
        
        create_btn = QPushButton("创建集合")
        create_btn.clicked.connect(self.create_collection)
        btn_layout.addWidget(create_btn)
        
        delete_btn = QPushButton("删除集合")
        delete_btn.clicked.connect(self.delete_collection)
        btn_layout.addWidget(delete_btn)
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh_collections)
        btn_layout.addWidget(refresh_btn)
        
        # 新增DOCX文档分析功能
        docx_btn = QPushButton("DOCX文档分析")
        docx_btn.clicked.connect(self.analyze_docx_document)
        btn_layout.addWidget(docx_btn)
        
        layout.addLayout(btn_layout)
        
        # 集合列表
        self.collections_tree = QTreeWidget()
        self.collections_tree.setHeaderLabels(["集合名称", "记录数", "字段数"])
        self.collections_tree.itemClicked.connect(self.on_collection_selected)
        layout.addWidget(self.collections_tree)
        
        # 集合信息显示
        info_group = QGroupBox("集合信息")
        info_layout = QFormLayout(info_group)
        
        self.collection_name_label = QLabel("-")
        self.collection_desc_label = QLabel("-")
        self.collection_fields_label = QLabel("-")
        
        info_layout.addRow("名称:", self.collection_name_label)
        info_layout.addRow("描述:", self.collection_desc_label)
        info_layout.addRow("字段:", self.collection_fields_label)
        
        layout.addWidget(info_group)
        
        return panel
    
    def _create_records_panel(self):
        """创建记录管理面板"""
        panel = QGroupBox("记录管理")
        layout = QVBoxLayout(panel)
        
        # 操作区域
        operation_layout = QHBoxLayout()
        
        add_record_btn = QPushButton("添加记录")
        add_record_btn.clicked.connect(self.add_record)
        operation_layout.addWidget(add_record_btn)
        
        edit_record_btn = QPushButton("编辑记录")
        edit_record_btn.clicked.connect(self.edit_record)
        operation_layout.addWidget(edit_record_btn)
        
        delete_record_btn = QPushButton("删除记录")
        delete_record_btn.clicked.connect(self.delete_record)
        operation_layout.addWidget(delete_record_btn)
        
        operation_layout.addStretch()
        
        # 搜索
        search_label = QLabel("搜索:")
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("输入关键词搜索...")
        self.search_edit.textChanged.connect(self.search_records)
        
        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(self.search_records)
        
        operation_layout.addWidget(search_label)
        operation_layout.addWidget(self.search_edit)
        operation_layout.addWidget(search_btn)
        
        layout.addLayout(operation_layout)
        
        # 记录表格
        self.records_table = QTableWidget()
        self.records_table.setAlternatingRowColors(True)
        self.records_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.records_table.horizontalHeader().setStretchLastSection(True)
        # 添加双击编辑功能
        self.records_table.itemDoubleClicked.connect(self.edit_record)
        layout.addWidget(self.records_table)
        
        # 统计信息
        self.stats_label = QLabel("选择一个集合查看记录")
        layout.addWidget(self.stats_label)
        
        return panel
    
    def refresh_collections(self):
        """刷新集合列表"""
        self.collections_tree.clear()
        
        collections = self.kb.get_all_collections()
        
        for name, info in collections.items():
            # 使用新的辅助方法获取字段数量
            field_count = len(self.get_collection_fields(name))
            
            item = QTreeWidgetItem([
                name,
                str(info.get('record_count', 0)),
                str(field_count)
            ])
            item.setData(0, Qt.UserRole, name)
            self.collections_tree.addTopLevelItem(item)
        
        self.statusBar().showMessage(f"已加载 {len(collections)} 个集合")
    
    def create_collection(self):
        """创建新集合"""
        dialog = CreateCollectionDialog(self)
        
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_collection_data()
            
            if not data:
                QMessageBox.warning(self, "警告", "请填写完整的集合信息")
                return
            
            try:
                success = self.kb.create_collection(
                    data['name'], 
                    data['fields'], 
                    data['description']
                )
                
                if success:
                    QMessageBox.information(self, "成功", f"集合 '{data['name']}' 创建成功")
                    self.refresh_collections()
                else:
                    QMessageBox.warning(self, "失败", "集合创建失败")
                    
            except Exception as e:
                QMessageBox.critical(self, "错误", f"创建集合时出错: {e}")
    
    def delete_collection(self):
        """删除集合"""
        current_item = self.collections_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "提示", "请选择要删除的集合")
            return
        
        collection_name = current_item.data(0, Qt.UserRole)
        
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除集合 '{collection_name}' 吗？\n此操作将删除所有相关数据，不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No  # 默认选择"否"
        )
        
        if reply == QMessageBox.Yes:
            try:
                # 使用KnowledgeDatabase的删除方法
                success = self.kb.delete_collection(collection_name)
                
                if success:
                    QMessageBox.information(self, "删除成功", f"集合 '{collection_name}' 已成功删除")
                    
                    # 刷新界面
                    self.refresh_collections()
                    self.records_table.setRowCount(0)  # 清空记录表
                    self.current_collection = None
                    
                    # 清空集合信息显示
                    self.collection_name_label.setText("未选择")
                    self.collection_desc_label.setText("")
                    self.collection_fields_label.setText("")
                    
                    print(f"✅ 集合 '{collection_name}' 删除成功")
                else:
                    QMessageBox.critical(self, "删除失败", f"无法删除集合 '{collection_name}'")
                    
            except Exception as e:
                QMessageBox.critical(self, "删除错误", f"删除集合时发生错误:\n{str(e)}")
                print(f"❌ 删除集合 '{collection_name}' 时出错: {e}")
                import traceback
                traceback.print_exc()
    
    def on_collection_selected(self, item, column):
        """集合被选中时的处理"""
        collection_name = item.data(0, Qt.UserRole)
        self.current_collection = collection_name
        
        # 更新集合信息
        collections = self.kb.get_all_collections()
        collection_info = collections.get(collection_name, {})
        
        self.collection_name_label.setText(collection_name)
        self.collection_desc_label.setText(collection_info.get('description', '无描述'))
        
        fields = self.get_collection_fields(collection_name)
        self.collection_fields_label.setText(', '.join(fields) if fields else '无字段')
        
        # 加载记录
        self.load_records(collection_name)
    
    def load_records(self, collection_name: str):
        """加载指定集合的记录"""
        try:
            records = self.kb.search_records(collection_name)
            fields = self.get_collection_fields(collection_name)
            
            # 设置表格
            self.records_table.setRowCount(len(records))
            self.records_table.setColumnCount(len(fields))
            self.records_table.setHorizontalHeaderLabels(fields)
            
            # 填充数据
            for row, record in enumerate(records):
                for col, field in enumerate(fields):
                    value = record.get(field, "")
                    item = QTableWidgetItem(str(value))
                    self.records_table.setItem(row, col, item)
            
            # 调整列宽
            self.records_table.resizeColumnsToContents()
            
            # 更新统计信息
            self.stats_label.setText(f"集合 '{collection_name}' 共有 {len(records)} 条记录")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载记录时出错: {e}")
            self.records_table.setRowCount(0)
            self.stats_label.setText("加载记录失败")
    
    def add_record(self):
        """添加记录"""
        if not hasattr(self, 'current_collection'):
            QMessageBox.warning(self, "提示", "请先选择一个集合")
            return
        
        fields = self.get_collection_fields(self.current_collection)
        
        if not fields:
            QMessageBox.warning(self, "警告", "该集合没有定义字段")
            return
        
        dialog = AddRecordDialog(self.current_collection, fields, self)
        
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_record_data()
            
            if not data:
                QMessageBox.warning(self, "警告", "请至少填写第一个字段")
                return
            
            try:
                success = self.kb.add_record(self.current_collection, data)
                
                if success:
                    QMessageBox.information(self, "成功", "记录添加成功")
                    self.load_records(self.current_collection)
                    self.refresh_collections()  # 更新记录计数
                else:
                    QMessageBox.warning(self, "失败", "记录添加失败")
                    
            except Exception as e:
                QMessageBox.critical(self, "错误", f"添加记录时出错: {e}")
    
    def delete_record(self):
        """删除记录"""
        current_row = self.records_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "提示", "请选择要删除的记录")
            return
        
        if not self.current_collection:
            QMessageBox.warning(self, "提示", "没有选择集合")
            return
        
        # 获取记录内容用于确认
        columns = self.records_table.columnCount()
        record_preview = []
        for col in range(min(3, columns)):  # 只显示前3个字段
            item = self.records_table.item(current_row, col)
            if item:
                record_preview.append(f"{self.records_table.horizontalHeaderItem(col).text()}: {item.text()}")
        
        preview_text = "\n".join(record_preview)
        if len(record_preview) < columns:
            preview_text += "\n..."
        
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除这条记录吗？\n\n{preview_text}\n\n此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No  # 默认选择"否"
        )
        
        if reply == QMessageBox.Yes:
            try:
                # 使用KnowledgeDatabase的删除方法（按索引删除）
                success = self.kb.delete_record_by_index(self.current_collection, current_row)
                
                if success:
                    QMessageBox.information(self, "删除成功", "记录已成功删除")
                    
                    # 刷新记录表
                    self.load_records(self.current_collection)
                    
                    # 更新集合信息中的记录计数
                    self.refresh_collections()
                    
                    print(f"✅ 记录删除成功，集合: {self.current_collection}, 索引: {current_row}")
                else:
                    QMessageBox.critical(self, "删除失败", "无法删除该记录")
                    
            except Exception as e:
                QMessageBox.critical(self, "删除错误", f"删除记录时发生错误:\n{str(e)}")
                print(f"❌ 删除记录时出错: {e}")
                import traceback
                traceback.print_exc()
    
    def edit_record(self):
        """编辑记录"""
        current_row = self.records_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "提示", "请选择要编辑的记录")
            return
        
        if not hasattr(self, 'current_collection') or not self.current_collection:
            QMessageBox.warning(self, "提示", "没有选择集合")
            return
        
        # 获取字段信息
        fields = self.get_collection_fields(self.current_collection)
        if not fields:
            QMessageBox.warning(self, "警告", "该集合没有定义字段")
            return
        
        # 获取当前记录的数据
        record_data = {}
        for col, field in enumerate(fields):
            item = self.records_table.item(current_row, col)
            if item:
                record_data[field] = item.text()
            else:
                record_data[field] = ""
        
        # 创建编辑对话框
        dialog = EditRecordDialog(self.current_collection, fields, record_data, current_row, self)
        
        if dialog.exec_() == QDialog.Accepted:
            new_data = dialog.get_record_data()
            
            if not new_data:
                QMessageBox.warning(self, "警告", "请至少填写第一个字段")
                return
            
            try:
                # 使用KnowledgeDatabase的更新方法
                success = self.kb.update_record_by_index(self.current_collection, current_row, new_data)
                
                if success:
                    QMessageBox.information(self, "成功", "记录修改成功")
                    self.load_records(self.current_collection)
                    # 保持选中状态
                    if current_row < self.records_table.rowCount():
                        self.records_table.selectRow(current_row)
                    print(f"✅ 记录编辑成功，集合: {self.current_collection}, 索引: {current_row}")
                else:
                    QMessageBox.warning(self, "失败", "记录修改失败")
                    
            except Exception as e:
                QMessageBox.critical(self, "错误", f"修改记录时出错: {e}")
                print(f"❌ 编辑记录时出错: {e}")
                import traceback
                traceback.print_exc()
    
    def search_records(self):
        """搜索记录"""
        if not hasattr(self, 'current_collection'):
            return
            
        query = self.search_edit.text().strip()
        
        try:
            if query:
                records = self.kb.search_records(self.current_collection, query=query)
            else:
                records = self.kb.search_records(self.current_collection)
            
            # 更新表格显示
            fields = self.get_collection_fields(self.current_collection)
            
            self.records_table.setRowCount(len(records))
            for row, record in enumerate(records):
                for col, field in enumerate(fields):
                    value = record.get(field, "")
                    item = QTableWidgetItem(str(value))
                    self.records_table.setItem(row, col, item)
            
            # 更新统计信息
            if query:
                self.stats_label.setText(f"搜索 '{query}' 找到 {len(records)} 条记录")
            else:
                self.stats_label.setText(f"集合 '{self.current_collection}' 共有 {len(records)} 条记录")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"搜索记录时出错: {e}")
    
    def analyze_docx_document(self):
        """分析DOCX文档"""
        try:
            dialog = DocxAnalysisDialog(self.kb, self)
            if dialog.exec_() == QDialog.Accepted:
                # 刷新界面
                self.refresh_collections()
                QMessageBox.information(self, "成功", "DOCX文档分析完成，数据已保存到知识库！")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"DOCX文档分析失败: {e}")


def main():
    """主函数"""
    app = QApplication(sys.argv)
    app.setApplicationName("知识库管理系统")
    
    # 设置样式
    app.setStyle('Fusion')
    
    # 创建主窗口
    window = KnowledgeManagementGUI()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
