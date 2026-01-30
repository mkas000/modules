#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
HTML检查和编辑对话框模块
用于人机协同编辑表格内容
"""

from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                            QTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QHeaderView,
                            QTabWidget, QGroupBox, QMessageBox, QWidget)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, pyqtSlot, QTimer
from PyQt5.QtGui import QFont

# 导入Web引擎组件
from PyQt5.QtWebEngineWidgets import QWebEngineView

# 导入表格结构修复器
try:
    # 相对导入（作为模块使用时）
    from .table_structure_fixer import TableStructureFixer
except ImportError:
    # 绝对导入（直接运行时）
    from table_structure_fixer import TableStructureFixer

import re
import json
import logging
from bs4 import BeautifulSoup

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WebContentBridge(QObject):
    """Web内容与Python通信的桥梁"""
    content_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()


class HtmlReviewDialog(QDialog):
    """HTML检查和编辑对话框"""
    
    def __init__(self, original_html, ai_html, parent=None):
        super().__init__(parent)
        self.original_html = original_html
        self.ai_html = ai_html
        self.current_html = ai_html  # 当前编辑的HTML
        self.web_view = None
        self.content_bridge = WebContentBridge()
        self.content_timer = QTimer()
        self.content_timer.timeout.connect(self._sync_web_content)
        self.content_timer.setSingleShot(True)
        
        self.setWindowTitle("HTML内容检查和编辑")
        self.setModal(True)
        self.resize(1200, 800)
        
        self._setup_ui()
        self._connect_signals()
        
    def _setup_ui(self):
        """设置UI布局"""
        layout = QVBoxLayout(self)
        
        # 创建按钮栏
        button_layout = QHBoxLayout()
        
        self.sync_from_web_btn = QPushButton("从Web同步内容")
        self.sync_to_web_btn = QPushButton("同步到Web预览")
        self.format_btn = QPushButton("格式化HTML")
        self.accept_btn = QPushButton("确认修改")
        self.reject_btn = QPushButton("取消")
        
        button_layout.addWidget(self.sync_from_web_btn)
        button_layout.addWidget(self.sync_to_web_btn)
        button_layout.addWidget(self.format_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.accept_btn)
        button_layout.addWidget(self.reject_btn)
        
        layout.addLayout(button_layout)
        
        # 创建主要内容区域
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        
        # 创建标签页
        content_tabs = QTabWidget()
        
        # HTML编辑标签页
        html_tab = QWidget()
        html_layout = QVBoxLayout(html_tab)
        
        # HTML编辑器说明
        html_label = QLabel("HTML源码编辑（可直接编辑HTML代码）:")
        html_label.setFont(QFont("Arial", 10, QFont.Bold))
        html_layout.addWidget(html_label)
        
        # HTML编辑器区域
        html_edit_widget = QWidget()
        html_edit_layout = QVBoxLayout(html_edit_widget)
        
        # HTML编辑器
        self.html_editor = QTextEdit()
        self.html_editor.setFont(QFont("Consolas", 10))
        self.html_editor.setPlainText(self.ai_html)
        html_edit_layout.addWidget(self.html_editor)
        
        html_layout.addWidget(html_edit_widget)
        content_tabs.addTab(html_tab, "HTML编辑")
        
        # Web预览标签页
        preview_widget = QWidget()
        preview_layout = QVBoxLayout(preview_widget)
        
        # Web预览说明
        preview_label = QLabel("Web可视化编辑（直接在网页中编辑表格内容）:")
        preview_label.setFont(QFont("Arial", 10, QFont.Bold))
        preview_layout.addWidget(preview_label)
        
        # 创建Web引擎视图
        self.web_view = QWebEngineView()
        
        # 设置初始HTML内容
        self._set_editable_html_content(self.ai_html)
        
        preview_layout.addWidget(self.web_view)
        content_tabs.addTab(preview_widget, "Web编辑")
        
        # 对比标签页
        compare_tab = QWidget()
        compare_layout = QVBoxLayout(compare_tab)
        
        # 创建对比区域
        compare_splitter = QSplitter(Qt.Horizontal)
        
        # 原始HTML组
        original_group = QGroupBox("原始表格")
        original_layout = QVBoxLayout(original_group)
        
        self.original_web_view = QWebEngineView()
        self._set_html_content(self.original_web_view, self.original_html)
        original_layout.addWidget(self.original_web_view)
        
        # AI填充HTML组
        ai_group = QGroupBox("AI填充表格")
        ai_layout = QVBoxLayout(ai_group)
        
        self.ai_web_view = QWebEngineView()
        self._set_html_content(self.ai_web_view, self.ai_html)
        ai_layout.addWidget(self.ai_web_view)
        
        compare_splitter.addWidget(original_group)
        compare_splitter.addWidget(ai_group)
        compare_splitter.setSizes([600, 600])
        
        compare_layout.addWidget(compare_splitter)
        content_tabs.addTab(compare_tab, "对比查看")
        
        content_layout.addWidget(content_tabs)
        layout.addWidget(content_widget)
        
    def _connect_signals(self):
        """连接信号"""
        self.sync_from_web_btn.clicked.connect(self._sync_from_web)
        self.sync_to_web_btn.clicked.connect(self._sync_to_web)
        self.format_btn.clicked.connect(self._format_html)
        self.accept_btn.clicked.connect(self.accept)
        self.reject_btn.clicked.connect(self.reject)
        
        # 连接HTML编辑器变化信号
        self.html_editor.textChanged.connect(self._on_html_changed)
        
    def _set_html_content(self, web_view, html_content):
        """设置Web视图的HTML内容（仅显示）"""
        html_template = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>表格预览</title>
            <style>
                * {{
                    box-sizing: border-box;
                }}
                body {{
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                    margin: 10px;
                    background-color: #ffffff;
                }}
                table {{
                    border-collapse: collapse;
                    width: 100%;
                    margin: 10px 0;
                    font-family: inherit !important;
                    font-size: inherit !important;
                }}
                th, td {{
                    border: 1px solid #ccc;
                    padding: 8px;
                    text-align: left;
                    font-family: inherit !important;
                    font-size: inherit !important;
                    line-height: inherit !important;
                }}
                th {{
                    background-color: #f5f5f5;
                    font-weight: bold;
                }}
                tr:nth-child(even) {{
                    background-color: #f9f9f9;
                }}
                tr:hover {{
                    background-color: #f0f0f0;
                }}
            </style>
        </head>
        <body>
            <div id="content">
                {html_content}
            </div>
        </body>
        </html>
        """
        web_view.setHtml(html_template)
        
    def _set_editable_html_content(self, html_content):
        """设置可编辑的HTML内容"""
        html_template = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>表格编辑</title>
            <style>
                * {{
                    box-sizing: border-box;
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                }}
                body {{
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                    margin: 10px;
                    background-color: #ffffff;
                }}
                table {{
                    border-collapse: collapse;
                    width: 100%;
                    margin: 10px 0;
                    font-family: inherit !important;
                    font-size: inherit !important;
                }}
                th, td {{
                    border: 1px solid #ccc;
                    padding: 8px;
                    text-align: left;
                    font-family: inherit !important;
                    font-size: inherit !important;
                    line-height: inherit !important;
                    position: relative;
                }}
                th {{
                    background-color: #f5f5f5;
                    font-weight: bold;
                }}
                tr:nth-child(even) {{
                    background-color: #f9f9f9;
                }}
                tr:hover {{
                    background-color: #f0f0f0;
                }}
                
                /* 可编辑单元格样式 */
                td[contenteditable="true"] {{
                    background-color: #fff5f5 !important;
                    cursor: text;
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                }}
                
                td[contenteditable="true"]:focus {{
                    background-color: #fffacd !important;
                    outline: 2px solid #4CAF50;
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                }}
                
                /* 编辑指示器样式 */
                .edit-indicator {{
                    position: absolute;
                    top: 2px;
                    right: 2px;
                    font-size: 10px;
                    color: #888;
                    pointer-events: none;
                    font-family: Arial, sans-serif !important;
                }}
                
                /* 强制字体一致性 */
                * {{
                    font-family: 'Microsoft YaHei', Arial, sans-serif !important;
                    font-size: 14px !important;
                    line-height: 1.4 !important;
                }}
            </style>
        </head>
        <body>
            <div id="toolbar" style="margin-bottom: 10px; padding: 5px; background-color: #f0f0f0; border-radius: 3px;">
                <small>提示：点击表格单元格进行编辑，内容会自动同步</small>
            </div>
            <div id="content">
                {html_content}
            </div>
            <script>
                // 强制应用一致的字体样式
                function enforceConsistentFont(element) {{
                    if (element) {{
                        element.style.fontFamily = 'Microsoft YaHei, Arial, sans-serif';
                        element.style.fontSize = '14px';
                        element.style.lineHeight = '1.4';
                        
                        // 也对子元素应用样式
                        const children = element.querySelectorAll('*');
                        children.forEach(child => {{
                            child.style.fontFamily = 'Microsoft YaHei, Arial, sans-serif';
                            child.style.fontSize = '14px';
                            child.style.lineHeight = '1.4';
                        }});
                    }}
                }}
                
                // 使表格单元格可编辑
                function makeTableEditable() {{
                    const tables = document.querySelectorAll('table');
                    tables.forEach(table => {{
                        const cells = table.querySelectorAll('td');
                        cells.forEach(cell => {{
                            cell.setAttribute('contenteditable', 'true');
                            cell.setAttribute('spellcheck', 'false');
                            
                            // 强制应用字体样式
                            enforceConsistentFont(cell);
                            
                            // 添加编辑指示器
                            const indicator = document.createElement('span');
                            indicator.className = 'edit-indicator';
                            indicator.innerHTML = '';
                            cell.appendChild(indicator);
                            
                            // 监听内容变化
                            cell.addEventListener('input', function() {{
                                // 强制应用字体样式
                                enforceConsistentFont(this);
                                notifyContentChange();
                            }});
                            
                            // 处理粘贴事件，清理格式
                            cell.addEventListener('paste', function(e) {{
                                e.preventDefault();
                                const text = (e.clipboardData || window.clipboardData).getData('text');
                                document.execCommand('insertText', false, text);
                                enforceConsistentFont(this);
                                notifyContentChange();
                            }});
                            
                            // 处理回车键
                            cell.addEventListener('keydown', function(e) {{
                                if (e.key === 'Enter') {{
                                    e.preventDefault();
                                    this.blur();
                                }}
                            }});
                            
                            // 获得焦点时强制字体样式
                            cell.addEventListener('focus', function() {{
                                enforceConsistentFont(this);
                            }});
                        }});
                    }});
                }}
                
                // 存储上次的内容，用于检测变化
                let lastContent = '';
                
                // 通知内容变化
                function notifyContentChange() {{
                    const content = document.getElementById('content').innerHTML;
                    // 移除编辑指示器
                    const cleanContent = content.replace(/<span class="edit-indicator">✎<\\/span>/g, '');
                    
                    // 只有内容真正变化时才通知
                    if (cleanContent !== lastContent) {{
                        lastContent = cleanContent;
                        console.log('Content changed:', cleanContent);
                        
                        // 将内容存储到window对象，供Python读取
                        window.currentContent = cleanContent;
                        
                        // 触发自定义事件
                        const event = new CustomEvent('contentChanged', {{
                            detail: {{ content: cleanContent }}
                        }});
                        document.dispatchEvent(event);
                    }}
                }}
                
                // 获取清理后的HTML内容
                function getCleanContent() {{
                    const content = document.getElementById('content').innerHTML;
                    return content.replace(/<span class="edit-indicator">✎<\\/span>/g, '');
                }}
                
                // 页面加载完成后初始化
                document.addEventListener('DOMContentLoaded', function() {{
                    makeTableEditable();
                    
                    // 初始化内容
                    lastContent = getCleanContent();
                    window.currentContent = lastContent;
                    
                    // 强制应用字体到所有元素
                    const allElements = document.querySelectorAll('*');
                    allElements.forEach(enforceConsistentFont);
                    
                    // 定期检查内容变化（作为备用方案）
                    setInterval(function() {{
                        const currentContent = getCleanContent();
                        if (currentContent !== lastContent) {{
                            lastContent = currentContent;
                            window.currentContent = currentContent;
                            console.log('Content changed (periodic check):', currentContent);
                        }}
                    }}, 1000);
                }});
            </script>
        </body>
        </html>
        """
        
        try:
            self.web_view.setHtml(html_template)
            logger.info("设置可编辑HTML内容成功")
        except Exception as e:
            logger.error(f"设置可编辑HTML内容失败: {e}")
            
    def _on_html_changed(self):
        """HTML编辑器内容变化时的处理"""
        # 延迟同步，避免频繁更新
        self.content_timer.start(1000)  # 1秒后同步
        
    def _sync_to_web(self):
        """将HTML编辑器的内容同步到Web预览"""
        try:
            html_content = self.html_editor.toPlainText()
            self._set_editable_html_content(html_content)
            self.current_html = html_content
            logger.info("HTML内容已同步到Web预览")
        except Exception as e:
            logger.error(f"同步到Web预览失败: {e}")
            
    def _sync_from_web(self):
        """从Web预览同步内容到HTML编辑器"""
        try:
            if self.web_view:
                # 执行JavaScript获取当前内容
                self.web_view.page().runJavaScript("window.currentContent || getCleanContent();", self._handle_web_content)
            else:
                QMessageBox.information(self, "提示", "Web预览界面未初始化")
        except Exception as e:
            QMessageBox.warning(self, "同步失败", f"从Web界面同步内容失败: {str(e)}")
            
    def _handle_web_content(self, content):
        """处理从Web界面获取的内容"""
        try:
            if content:
                # 更新HTML编辑器
                self.html_editor.setPlainText(content)
                self.current_html = content
                QMessageBox.information(self, "同步完成", "Web界面内容已同步到HTML编辑器")
            else:
                QMessageBox.warning(self, "同步失败", "未能获取Web界面内容")
        except Exception as e:
            QMessageBox.warning(self, "同步失败", f"同步Web内容失败: {str(e)}")
            
    def _sync_web_content(self):
        """同步Web内容（由定时器触发）"""
        self._sync_to_web()
        
    def _format_html(self):
        """格式化HTML代码"""
        try:
            html_content = self.html_editor.toPlainText()
            soup = BeautifulSoup(html_content, 'html.parser')
            formatted_html = soup.prettify()
            self.html_editor.setPlainText(formatted_html)
            logger.info("HTML格式化完成")
        except Exception as e:
            logger.error(f"HTML格式化失败: {e}")
            QMessageBox.warning(self, "格式化失败", f"HTML格式化失败: {str(e)}")
    
    def accept(self):
        """确认修改"""
        try:
            # 检查是否有未同步的Web内容
            if self.web_view:
                def check_and_accept(content):
                    if content and content != self.html_editor.toPlainText():
                        # 有未同步的内容，询问用户
                        reply = QMessageBox.question(self, "警告", 
                                                   "检测到Web界面有未同步的内容，是否要同步？",
                                                   QMessageBox.Yes | QMessageBox.No)
                        
                        if reply == QMessageBox.Yes:
                            self.html_editor.setPlainText(content)
                            self.current_html = content
                    
                    # 最终确认
                    self.current_html = self.html_editor.toPlainText()
                    super(HtmlReviewDialog, self).accept()
                
                self.web_view.page().runJavaScript("window.currentContent || getCleanContent();", check_and_accept)
            else:
                self.current_html = self.html_editor.toPlainText()
                super().accept()
                
        except Exception as e:
            logger.error(f"确认修改时出错: {e}")
            self.current_html = self.html_editor.toPlainText()
            super().accept()
    
    def get_final_html(self):
        """获取最终的HTML内容"""
        return self.current_html
