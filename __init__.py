#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
DOCX智能处理器模块包
包含各个功能模块的导入和初始化 - 完整功能版本
"""

__version__ = "2.0.0"
__author__ = "DOCX Smart Processor Team"

# 导入主要模块
from .table_structure_fixer import TableStructureFixer
from .docx_table_extractor import DocxTableExtractor
from .html_to_xml_converter import HTMLToXMLConverter
from .processing_thread import ProcessingThread
from .html_review_dialog import HTMLReviewDialog
from .main_window import DocxSmartProcessor

# 导出主要类
__all__ = [
    'TableStructureFixer',
    'DocxTableExtractor', 
    'HTMLToXMLConverter',
    'ProcessingThread',
    'HTMLReviewDialog',
    'DocxSmartProcessor'
]

def get_version():
    """获取版本信息"""
    return __version__

def create_processor():
    """创建处理器实例"""
    return DocxSmartProcessor()

# 模块信息
MODULE_INFO = {
    "name": "DOCX Smart Processor Modules - Complete Edition",
    "version": __version__,
    "description": "DOCX智能处理器功能模块集合 - 完整功能重新提取版本",
    "modules": {
        "table_structure_fixer": "表格结构修复模块 - 完整的表格结构分析和修复功能",
        "docx_table_extractor": "DOCX表格提取模块 - 高级XML到HTML转换，支持复杂跨行跨列", 
        "html_to_xml_converter": "HTML到XML转换模块 - 标准HTML到Word XML格式转换",
        "processing_thread": "后台处理线程模块 - 完整的AI填充和用户交互流程",
        "html_review_dialog": "HTML评审对话框模块 - 人机协同编辑界面",
        "main_window": "主窗口界面模块 - 完整的用户界面和功能集成"
    }
}

print(f"✅ 完整模块化版本加载成功 - 版本 {__version__}")
print("📦 所有功能已从原始docx_smart_processor.py完整迁移")

print(f"📦 {MODULE_INFO['name']} v{__version__} 加载完成")
print(f"📋 包含 {len(MODULE_INFO['modules'])} 个功能模块")
