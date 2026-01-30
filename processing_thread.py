#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
处理线程模块
用于在后台执行DOCX表格处理任务
"""

import os
import shutil
import time
from pathlib import Path
from typing import Dict, List, Any
from PyQt5.QtCore import QThread, pyqtSignal

# 导入其他模块
try:
    # 相对导入（作为模块使用时）
    from .docx_table_extractor import DocxTableExtractor

    from .xml_processor import XMLProcessor
except ImportError:
    # 绝对导入（直接运行时）
    from docx_table_extractor import DocxTableExtractor

    from xml_processor import XMLProcessor

# 导入外部依赖
try:
    from knowledge_base import KnowledgeDatabase
    from ai_document_analyzer import AIDocumentAnalyzer
    from unified_ai_client import UnifiedAIClient
    
    print("✅ ProcessingThread: 成功导入AI和知识库模块")
    
except ImportError as e:
    print(f"警告：ProcessingThread无法导入外部依赖 - {e}")
    KnowledgeDatabase = None
    AIDocumentAnalyzer = None 
    UnifiedAIClient = None


class ProcessingThread(QThread):
    """处理线程"""
    progress_updated = pyqtSignal(int)
    status_updated = pyqtSignal(str)
    stage_updated = pyqtSignal(str)
    finished_signal = pyqtSignal(dict)
    error_signal = pyqtSignal(str)
    html_review_required = pyqtSignal(dict)  # 新增：请求用户检查HTML的信号
    
    def __init__(self, docx_file: str, kb_database, ai_client, selected_tables: List[Dict] = None, output_path: str = None, convert_mode: int = 0):
        super().__init__()
        self.docx_file = docx_file
        self.kb_database = kb_database
        self.ai_client = ai_client
        self.selected_tables = selected_tables or []  # 选中的表格列表
        self.output_path = output_path  # 输出路径
        self.convert_mode = convert_mode  # 转换模式: 0=自动选择, 1=强制AI, 2=仅简单转换器
        self.results = {}
        self.current_table_data = None  # 当前正在处理的表格数据
        self.user_confirmed = False  # 用户确认标志
        self.modified_html = None  # 用户修改后的HTML
        self.timing_stats = {}  # 时间统计
        
        # 初始化XML处理器
        self.xml_processor = XMLProcessor()
        
        # 初始化专用AI客户端
        self._init_specialized_ai_clients()
    
    def _init_specialized_ai_clients(self):
        """初始化专用AI客户端"""
        try:
            from unified_ai_client import UnifiedAIClient
            
            # HTML填充专用客户端 - qwen-plus (更适合理解和生成内容)
            self.html_filling_client = UnifiedAIClient()
            self.html_filling_client.set_current_model("qwen-plus")
            print("🤖 HTML填充客户端: qwen-plus")

            # XML转换专用客户端 - qwen-plus
            self.xml_conversion_client = UnifiedAIClient()
            self.xml_conversion_client.set_current_model("qwen-plus")
            print("⚡ XML转换客户端: qwen-plus")

        except Exception as e:
            print(f"⚠️ 专用AI客户端初始化失败，使用默认客户端: {e}")
            self.html_filling_client = self.ai_client
            self.xml_conversion_client = self.ai_client
    
    def run(self):
        """执行处理流程"""
        start_time = time.time()
        
        try:
            # 初始化时间统计
            self.timing_stats = {
                'total_start': start_time,
                'extraction_time': 0,
                'ai_filling_time': 0,
                'user_review_time': 0,
                'html_to_xml_time': 0,
                'docx_modification_time': 0,
                'table_times': []
            }
            
            # 使用预选的表格或重新提取
            if self.selected_tables:
                tables = self.selected_tables
                self.stage_updated.emit("📋 使用预选表格...")
                self.status_updated.emit(f"使用 {len(tables)} 个预选表格")
            else:
                # 阶段1：提取表格
                extraction_start = time.time()
                self.stage_updated.emit("📄 提取DOCX表格...")
                self.progress_updated.emit(10)
                
                extractor = DocxTableExtractor()
                tables = extractor.extract_tables_from_docx(self.docx_file)
                
                if not tables:
                    self.error_signal.emit("未找到表格")
                    return
                
                extraction_time = time.time() - extraction_start
                self.timing_stats['extraction_time'] = extraction_time
                self.status_updated.emit(f"提取到 {len(tables)} 个表格 (耗时: {extraction_time:.2f}秒)")
            
            self.progress_updated.emit(20)
            
            # 阶段2：处理每个表格
            # 使用当前选择的模型创建AI分析器，但跳过连接测试以避免阻塞
            current_model = self.ai_client.selected_model if self.ai_client else None
            
            # 使用已经初始化的AI客户端创建分析器，避免重复初始化
            try:
                # 检查AI分析器是否可用
                if AIDocumentAnalyzer is None:
                    self.error_signal.emit("AI分析器模块导入失败")
                    return
                
                # 创建AI分析器时不进行连接测试
                ai_analyzer = AIDocumentAnalyzer(kb=self.kb_database, selected_model=current_model)
                
                # 直接复用已测试的AI客户端，避免重复测试
                if self.ai_client:
                    ai_analyzer.ai_client = self.ai_client
                    ai_analyzer.is_available = True  # 直接设置为可用，因为主线程已测试过
                    
            except Exception as e:
                self.error_signal.emit(f"初始化AI分析器失败: {str(e)}")
                return
            
            processed_tables = []
            
            # 添加AI填充阶段开始提示
            print("=" * 50)
            print("🚀 开始AI智能填充阶段")
            print(f"📊 共有 {len(tables)} 个表格需要处理")
            print("=" * 50)
            
            for i, table in enumerate(tables):
                table_start_time = time.time()
                
                # 安全获取表格索引
                table_index = table.get('index')
                if table_index is None:
                    table_index = i + 1  # 使用循环索引作为备用
                    print(f"⚠️ 表格索引为空，使用备用索引: {table_index}")
                
                table_timing = {'index': table_index, 'start_time': table_start_time}
                
                self.stage_updated.emit(f"🤖 处理表格 {i+1}/{len(tables)}...")
                
                # 步骤1: XML → HTML (已在提取时完成)
                original_html = table['html_content']
                original_xml = table['xml_content']
                
                # 步骤2: 使用AI根据知识库和表格关系填充HTML
                ai_start = time.time()
                self.stage_updated.emit(f"🧠 AI分析表格 {i+1}/{len(tables)}...")
                
                # 安全计算表格索引（从0开始）
                zero_based_index = table_index - 1 if table_index is not None else i
                filled_html = self._fill_html_with_ai_enhanced(original_html, ai_analyzer, zero_based_index)
                ai_time = time.time() - ai_start
                table_timing['ai_time'] = ai_time
                self.timing_stats['ai_filling_time'] += ai_time
                
                # 步骤3: 等待用户检查和确认填充的HTML
                review_start = time.time()
                self.stage_updated.emit(f"⏸️ 等待用户确认表格 {i+1}/{len(tables)}...")
                self.current_table_data = {
                    'index': table_index,
                    'original_html': original_html,
                    'filled_html': filled_html,
                    'original_xml': original_xml
                }
                
                # 发送信号请求用户检查
                self.html_review_required.emit(self.current_table_data)
                
                # 等待用户确认，但设置超时避免无限等待
                timeout_counter = 0
                max_timeout = 3000  # 最多等待300秒 (300 * 100ms)
                
                while not self.user_confirmed and timeout_counter < max_timeout:
                    self.msleep(100)  # 暂停100毫秒
                    timeout_counter += 1
                
                # 如果超时，自动确认
                if timeout_counter >= max_timeout:
                    print("⚠️ 用户确认超时，自动使用AI填充结果")
                    self.user_confirmed = True
                
                review_time = time.time() - review_start
                table_timing['review_time'] = review_time
                self.timing_stats['user_review_time'] += review_time
                
                # 使用用户确认或修改后的HTML
                final_html = self.modified_html if self.modified_html else filled_html
                
                # 步骤4: HTML → XML 转换
                conversion_start = time.time()
                self.stage_updated.emit(f"🔄 转换HTML到XML {i+1}/{len(tables)}...")
                new_xml = self._convert_html_to_xml(final_html, original_xml)
                conversion_time = time.time() - conversion_start
                table_timing['conversion_time'] = conversion_time
                self.timing_stats['html_to_xml_time'] += conversion_time
                
                table_total_time = time.time() - table_start_time
                table_timing['total_time'] = table_total_time
                self.timing_stats['table_times'].append(table_timing)
                
                processed_tables.append({
                    'index': table_index,
                    'original_xml': original_xml,
                    'original_html': original_html,
                    'filled_html': final_html,
                    'new_xml': new_xml,
                    'start_pos': table.get('start_pos', 0),
                    'end_pos': table.get('end_pos', 0),
                    'timing': table_timing
                })
                
                # 重置确认状态
                self.user_confirmed = False
                self.modified_html = None
                
                progress = 20 + (i + 1) * 60 // len(tables)
                self.progress_updated.emit(progress)
                
                # 显示当前表格处理时间
                self.status_updated.emit(f"表格 {i+1} 处理完成 (耗时: {table_total_time:.2f}秒)")
                print(f"✅ 表格 {i+1}/{len(tables)} 处理完成")
            
            # AI填充阶段完成提示
            print("=" * 50)
            print("🎉 所有表格AI智能填充完成")
            print("=" * 50)
            
            # 阶段3：替换DOCX
            docx_start = time.time()
            self.stage_updated.emit("📝 修改DOCX文件...")
            self.progress_updated.emit(85)
            
            output_file = self._modify_docx(processed_tables)
            docx_time = time.time() - docx_start
            self.timing_stats['docx_modification_time'] = docx_time
            
            total_time = time.time() - start_time
            self.timing_stats['total_time'] = total_time
            
            self.progress_updated.emit(100)
            self.stage_updated.emit("✅ 处理完成")
            
            # 显示总时间统计
            self.status_updated.emit(f"处理完成！总耗时: {total_time:.2f}秒")
            
            self.results = {
                'tables': processed_tables,
                'output_file': output_file,
                'original_file': self.docx_file,
                'timing_stats': self.timing_stats
            }
            
            self.finished_signal.emit(self.results)
            
        except Exception as e:
            self.error_signal.emit(f"处理失败: {str(e)}")
    
    def user_confirm_html(self, modified_html: str = None):
        """用户确认HTML内容"""
        self.modified_html = modified_html
        self.user_confirmed = True
    
    def _xml_to_html_for_preview(self, table_xml: str) -> str:
        """将XML转换为HTML用于预览显示"""
        try:
            import re
            
            # 清理XML命名空间
            cleaned_xml = re.sub(r'<w:tbl[^>]*>', '<table border="1">', table_xml)
            cleaned_xml = re.sub(r'</w:tbl>', '</table>', cleaned_xml)
            cleaned_xml = re.sub(r'<w:tr[^>]*>', '<tr>', cleaned_xml)
            cleaned_xml = re.sub(r'</w:tr>', '</tr>', cleaned_xml)
            cleaned_xml = re.sub(r'<w:tc[^>]*>', '<td>', cleaned_xml)
            cleaned_xml = re.sub(r'</w:tc>', '</td>', cleaned_xml)
            
            # 提取文本内容
            text_pattern = r'<w:t[^>]*>(.*?)</w:t>'
            
            def replace_text(match):
                text = match.group(1)
                # 解码XML实体
                text = (text.replace('&lt;', '<')
                           .replace('&gt;', '>')
                           .replace('&amp;', '&')
                           .replace('&quot;', '"')
                           .replace('&apos;', "'"))
                return text
            
            # 替换文本标签
            cleaned_xml = re.sub(text_pattern, replace_text, cleaned_xml)
            
            # 移除所有其他w:标签
            cleaned_xml = re.sub(r'<w:[^>]*>', '', cleaned_xml)
            cleaned_xml = re.sub(r'</w:[^>]*>', '', cleaned_xml)
            
            # 清理空白
            cleaned_xml = re.sub(r'\s+', ' ', cleaned_xml)
            cleaned_xml = cleaned_xml.strip()
            
            return cleaned_xml if cleaned_xml else "<table><tr><td>无法解析表格内容</td></tr></table>"
            
        except Exception as e:
            return f"<table><tr><td>预览生成失败: {str(e)}</td></tr></table>"
    
    def _fill_html_with_ai_enhanced(self, html_content: str, ai_analyzer, table_index: int) -> str:
        """增强版AI填充，支持主次表格关系和AI验证反馈指导"""

        try:
            # 1. 基础表格分析
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            table = soup.find('table')
            
            if not table:
                return html_content
            
            # 2. 获取表格分析结果
            table_analysis = self._analyze_table_for_kb_matching_enhanced(html_content)
            
            # 3. 构建知识库上下文
            kb_context = self._retrieve_kb_context_enhanced(table_analysis, ai_analyzer)
            
            # 4. 第一次填充
            filled_html = self._perform_ai_fill(html_content, kb_context, table_analysis, table_index, ai_analyzer)
            
            # 5. AI验证填充结果并获取反馈
            print("🔍 验证填充结果...")
            validation_result = self._ai_validate_filled_table(html_content, filled_html, kb_context)
            
            # 6. 如果验证失败，使用反馈指导重新填充
            if not validation_result.get("is_valid", False):
                print("⚠️ 第一次填充验证失败，根据反馈重新填充...")
                
                # 获取验证反馈
                feedback = validation_result.get("feedback", "")
                issues = validation_result.get("issues", [])
                
                # 使用反馈指导重新填充
                refilled_html = self._perform_ai_fill_with_feedback(
                    html_content, kb_context, table_analysis, table_index, feedback, issues, ai_analyzer
                )
                
                # 验证重新填充的结果
                refill_validation_result = self._ai_validate_filled_table(html_content, refilled_html, kb_context)
                
                if refill_validation_result.get("is_valid", False):
                    print("✅ 根据反馈重新填充验证通过")
                    return refilled_html
                else:
                    print("⚠️ 根据反馈重新填充仍然验证失败，使用第一次填充结果")
                    return filled_html
            else:
                print("✅ 填充验证通过")
                return filled_html
                
        except Exception as e:
            print(f"❌ 表格{table_index + 1} 增强AI填充失败: {e}")
            # 发生异常时返回原始HTML，避免递归调用
            return html_content
    
    def _perform_ai_fill_with_feedback(self, html_content: str, kb_context: str, table_analysis: Dict, 
                                      table_index: int, feedback: str, issues: List[Dict], ai_analyzer) -> str:
        """根据验证反馈执行AI填充操作"""
        try:
            # 构建包含反馈的AI提示
            instruction = self._build_enhanced_kb_aware_prompt_with_feedback(
                html_content, kb_context, table_analysis, feedback, issues
            )
            
            # 使用LangChain进行AI调用
            from langchain_core.messages import HumanMessage, SystemMessage
            
            messages = [
                SystemMessage(content="""你是一个专业的表格智能填充助手。你需要根据提供的知识库信息、表格关系信息和验证反馈，智能填充表格中的空白单元格。

📋 填充原则：
1. 优先使用知识库中的精确匹配信息
2. 利用主次表格关系确保数据一致性
3. 理解表格语义和字段含义
4. 保持数据逻辑性和关联性
5. 只填充有足够信息支撑的单元格
6. 保持HTML表格结构完全不变
7. 如果信息不足，保持空白而不是猜测
8. 仅填入空白的<td>，避免覆盖已有内容
9. 特别注意验证反馈中提到的问题，避免重复错误

🔗 关系处理：
- 主表格：作为权威数据源，填充重要信息
- 次表格：与主表格保持一致，补充详细信息
- 全局关联：所有表格共享公共信息，确保一致性

🎯 返回要求：
- 返回完整的HTML表格代码
- 新填入的内容要与原表格风格一致
- 确保所有HTML标签正确闭合
- 保持与相关表格的数据一致性
- 根据验证反馈改进填充质量"""),
                HumanMessage(content=instruction)
            ]
            
            # 使用LangChain进行HTML智能填充
            print("🤖 根据反馈使用LangChain进行HTML智能填充...")
            ai_response = self.html_filling_client.langchain_llm.invoke(messages)
            response_text = ai_response.content if hasattr(ai_response, 'content') else str(ai_response)
            
            if response_text and '<table' in response_text.lower():
                # 提取AI返回的表格HTML
                import re
                table_match = re.search(r'<table[^>]*>.*?</table>', response_text, re.DOTALL | re.IGNORECASE)
                if table_match:
                    filled_html = table_match.group(0)
                    
                    # 验证填充结果
                    if self._validate_filled_table(html_content, filled_html):
                        print(f"✅ 表格{table_index + 1} 根据反馈AI智能填充成功，长度: {len(filled_html)}")
                        return filled_html
                    else:
                        print(f"⚠️ 表格{table_index + 1} 根据反馈AI填充结果验证失败，返回原始表格")
                        return html_content
            
            # 如果AI处理失败，回退到原始方法
            print(f"⚠️ 表格{table_index + 1} 根据反馈填充失败，返回原始表格")
            return html_content
            
        except Exception as e:
            print(f"❌ 表格{table_index + 1} 根据反馈AI填充失败: {e}")
            # 发生异常时返回原始HTML，避免递归调用
            return html_content
    
    def _perform_ai_fill(self, html_content: str, kb_context: str, table_analysis: Dict, table_index: int, ai_analyzer, is_retry: bool = False) -> str:
        """执行AI填充操作"""
        try:
            # 构建AI提示
            instruction = self._build_enhanced_kb_aware_prompt(html_content, kb_context, table_analysis, is_retry)
            
            # 使用LangChain进行AI调用
            from langchain_core.messages import HumanMessage, SystemMessage
            
            messages = [
                SystemMessage(content="""你是一个专业的表格智能填充助手。你需要根据提供的知识库信息和表格关系信息，智能填充表格中的空白单元格。

📋 填充原则：
1. 优先使用知识库中的精确匹配信息
2. 利用主次表格关系确保数据一致性
3. 理解表格语义和字段含义
4. 保持数据逻辑性和关联性
5. 只填充有足够信息支撑的单元格
6. 保持HTML表格结构完全不变
7. 如果信息不足，保持空白而不是猜测
8. 仅填入空白的<td>，避免覆盖已有内容

🔗 关系处理：
- 主表格：作为权威数据源，填充重要信息
- 次表格：与主表格保持一致，补充详细信息
- 全局关联：所有表格共享公共信息，确保一致性

🎯 返回要求：
- 返回完整的HTML表格代码
- 新填入的内容要与原表格风格一致
- 确保所有HTML标签正确闭合
- 保持与相关表格的数据一致性"""),
                HumanMessage(content=instruction)
            ]
            
            # 使用LangChain进行HTML智能填充
            print(f"🤖 开始处理表格 {table_index + 1}：调用内容生成Agent智能填充...")
            
            ai_response = self.html_filling_client.langchain_llm.invoke(messages)
            response_text = ai_response.content if hasattr(ai_response, 'content') else str(ai_response)
            
            if response_text and '<table' in response_text.lower():
                # 提取AI返回的表格HTML
                import re
                table_match = re.search(r'<table[^>]*>.*?</table>', response_text, re.DOTALL | re.IGNORECASE)
                if table_match:
                    filled_html = table_match.group(0)
                    
                    # 验证填充结果
                    if self._validate_filled_table(html_content, filled_html):
                        print(f"✅ 表格{table_index + 1} AI智能填充成功，长度: {len(filled_html)}")
                        return filled_html
                    else:
                        print(f"⚠️ 表格{table_index + 1} AI填充结果验证失败，返回原始表格")
                        return html_content
            
            # 如果AI处理失败，返回原始表格
            print(f"⚠️ 表格{table_index + 1} 增强填充失败，返回原始表格")
            return html_content
            
        except Exception as e:
            print(f"❌ 表格{table_index + 1} 增强AI填充失败: {e}")
            # 发生异常时返回原始HTML，避免递归调用
            return html_content
    
    def _analyze_table_for_kb_matching_enhanced(self, html_content: str) -> Dict:
        """简化的表格分析：仅提取所有<td>标签中的非空信息"""

        print("正在调用解析Agent分析表格结构...")

        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            table = soup.find('table')
            
            if not table:
                return {}
            
            # 简化的分析结果
            analysis = {
                'cell_texts': [],        # 所有非空单元格文本
                'empty_cells': [],       # 空单元格位置
                'table_structure': {
                    'rows': 0,
                    'cols': 0
                }
            }
            
            rows = table.find_all('tr')
            analysis['table_structure']['rows'] = len(rows)
            
            # 遍历所有单元格，提取非空<td>内容
            for row_idx, row in enumerate(rows):
                cells = row.find_all(['td', 'th'])
                analysis['table_structure']['cols'] = max(analysis['table_structure']['cols'], len(cells))
                
                for cell_idx, cell in enumerate(cells):
                    cell_text = cell.get_text(strip=True)
                    
                    if cell_text:
                        # 记录非空单元格信息
                        analysis['cell_texts'].append({
                            'row': row_idx,
                            'col': cell_idx,
                            'text': cell_text,
                            'position': f'第{row_idx+1}行第{cell_idx+1}列'
                        })
                    else:
                        # 记录空单元格位置
                        analysis['empty_cells'].append({
                            'row': row_idx,
                            'col': cell_idx,
                            'position': f'第{row_idx+1}行第{cell_idx+1}列'
                        })
            
            # 输出提取到的信息集合
            self._output_extracted_info_set(analysis)
            return analysis
            
        except Exception as e:
            print(f"❌ 表格分析失败: {e}")
            return {}
    
    def _output_extracted_info_set(self, analysis):
        """输出提取到的信息集合"""
        print("=" * 80)
        print("📋 表格信息提取结果")
        print("=" * 80)
        
        # 统计信息
        non_empty_count = len(analysis['cell_texts'])
        empty_count = len(analysis['empty_cells'])
        total_count = non_empty_count + empty_count
        
        print(f"📊 总计: {total_count} 个单元格")
        print(f"✅ 非空单元格: {non_empty_count} 个")
        print(f"⭕ 空单元格: {empty_count} 个")
        print("-" * 80)
        
        # 输出非空单元格详细信息
        if analysis['cell_texts']:
            print("📝 非空单元格内容:")
            print("-" * 40)
            for i, cell_info in enumerate(analysis['cell_texts'], 1):
                content = cell_info['text'].strip()
                position = cell_info.get('position', 'N/A')
                
                # 内容预览（限制长度）
                if len(content) > 50:
                    content_preview = content[:47] + "..."
                else:
                    content_preview = content
                
                print(f"  {i:3d}. 位置: {position}")
                print(f"       内容: {content_preview}")
                if len(content) > 50:
                    print(f"       完整: {content}")
                print()
        
        # 输出空单元格位置信息
        if analysis['empty_cells']:
            print("📍 空单元格位置:")
            print("-" * 40)
            positions = [cell.get('position', 'N/A') for cell in analysis['empty_cells']]
            # 每行显示10个位置
            for i in range(0, len(positions), 10):
                batch = positions[i:i+10]
                print(f"       {', '.join(batch)}")
            print("-" * 40)

        print("✅ 表格分析完成")

        print("=" * 80)
       
    
    def _retrieve_kb_context_enhanced(self, table_analysis: Dict, ai_analyzer) -> str:
        """逐步匹配机制：对字段信息集合进行分批匹配知识库"""


        print("正在调用知识检索Agent检索信息...")

        try:
            if not ai_analyzer.kb:
                return "知识库不可用"
            
            # 获取字段信息集合
            cell_texts = table_analysis.get('cell_texts', [])
            if not cell_texts:
                return "表格无有效内容"
            
            # 逐步匹配结果记录
            matched_collections = []  # 记录匹配到的知识库集合名
            all_matched_contexts = []  # 存储所有匹配到的上下文信息
            remaining_fields = cell_texts.copy()  # 剩余待匹配的字段
            
            print(f"🔍 开始逐步匹配机制，共 {len(remaining_fields)} 个字段待匹配")
            
            # 获取所有知识库集合
            all_collections = ai_analyzer.kb.get_all_collections()
            if not all_collections:
                return "知识库为空"
            
            iteration = 1
            while remaining_fields and iteration <= 5:  # 最多5轮匹配
                print(f"📋 第 {iteration} 轮匹配，剩余字段: {len(remaining_fields)} 个")
                
                # 构建当前轮次的搜索查询
                current_keywords = []
                for field_info in remaining_fields:
                    text = field_info.get('text', '').strip()
                    if text and len(text) > 1:
                        current_keywords.append(text)
                
                if not current_keywords:
                    print("⚠️ 无有效关键词，结束匹配")
                    break
                
                # 执行这一轮的知识库搜索
                round_result = self._search_kb_for_current_round(current_keywords, all_collections, ai_analyzer)
                
                if round_result and round_result['matched']:
                    # 记录匹配结果
                    collection_name = round_result['collection_name']
                    context = round_result['context']
                    matched_keywords = round_result['matched_keywords']
                    
                    print(f"✅ 第 {iteration} 轮匹配成功: 知识库 '{collection_name}', 匹配关键词: {len(matched_keywords)} 个")
                    
                    # 记录匹配的知识库和上下文
                    if collection_name not in matched_collections:
                        matched_collections.append(collection_name)
                    
                    all_matched_contexts.append({
                        'collection': collection_name,
                        'context': context,
                        'matched_keywords': matched_keywords,
                        'iteration': iteration
                    })
                    
                    # 从剩余字段中移除已匹配的字段
                    remaining_fields = self._remove_matched_fields(remaining_fields, matched_keywords)
                    print(f"🗑️ 移除已匹配字段，剩余: {len(remaining_fields)} 个")
                else:
                    print(f"❌ 第 {iteration} 轮匹配失败，无相关信息")
                    break
                
                iteration += 1
            
            # 构建最终的知识库上下文
            final_context = self._build_final_kb_context(matched_collections, all_matched_contexts)
            
            print(f"🎯 逐步匹配完成:")
            print(f"   - 匹配轮次: {iteration - 1}")
            print(f"   - 匹配到的知识库: {matched_collections}")
            print(f"   - 最终剩余字段: {len(remaining_fields)} 个")

            print("✅ 知识检索完成")

            return final_context
                
        except Exception as e:
            print(f"❌ 逐步匹配机制失败: {e}")
            return "知识库检索失败"
        finally:
            print("=" * 80)
    
    def _search_kb_for_current_round(self, keywords, all_collections, ai_analyzer):
        """为当前轮次搜索知识库"""
        try:
            best_match = None
            best_score = 0
            
            # 限制每轮使用的关键词数量
            batch_keywords = keywords[:8]
            
            for collection_name in all_collections:
                try:
                    matched_keywords = []
                    collection_context = []
                    
                    # 特殊处理：如果关键词包含集合名称，直接获取所有记录并立即返回
                    used_full_collection = False
                    if any(keyword.lower() in collection_name.lower() or collection_name.lower() in keyword.lower() 
                           for keyword in batch_keywords):
                        print(f"🎯 特殊处理: 获取 '{collection_name}' 集合的所有记录")
                        try:
                            all_results = ai_analyzer.kb.get_all_records(collection_name)
                            if all_results:
                                # 收集所有匹配的关键词（用于日志）
                                matched_keywords.extend([kw for kw in batch_keywords 
                                                       if kw.lower() in collection_name.lower() or collection_name.lower() in kw.lower()])
                                
                                # 格式化所有记录
                                for result in all_results:
                                    formatted = self._format_kb_record(result)
                                    if formatted:
                                        collection_context.append(formatted)
                                
                                print(f"✅ 获取到 {len(all_results)} 条完整记录，格式化为 {len(collection_context)} 条上下文")
                                
                                # 如果成功获取到记录，直接返回（不再与其他集合竞争）
                                if collection_context:
                                    print(f"🚀 特殊处理成功，直接返回 '{collection_name}' 集合数据")
                                    return {
                                        'matched': True,
                                        'collection_name': collection_name,
                                        'context': '\n'.join(collection_context),
                                        'matched_keywords': matched_keywords,
                                        'match_score': 1.0  # 给予满分
                                    }
                                
                                used_full_collection = True
                        except Exception as e:
                            print(f"⚠️ 获取全部记录失败: {e}")
                    
                    # 如果没有使用完整集合获取，则进行关键词搜索
                    if not used_full_collection:
                        for keyword in batch_keywords:
                            results = ai_analyzer.kb.search_records(
                                collection_name, keyword, limit=10  # 增加搜索限制，确保获取更多记录
                            )
                            if results:
                                matched_keywords.append(keyword)
                                for result in results:
                                    collection_context.append(self._format_kb_record(result))
                    
                    # 计算匹配分数
                    match_score = len(matched_keywords) / len(batch_keywords) if batch_keywords else 0
                    
                    # 如果找到更好的匹配（必须有上下文内容）
                    if match_score > best_score and matched_keywords and collection_context:
                        best_match = {
                            'matched': True,
                            'collection_name': collection_name,
                            'context': '\n'.join(collection_context),
                            'matched_keywords': matched_keywords,
                            'match_score': match_score
                        }
                        best_score = match_score
                        
                        # 如果匹配度很高，直接返回
                        if match_score >= 0.8:  # 提高阈值，避免过早停止
                            break
                            
                except Exception as e:
                    print(f"⚠️ 搜索集合 {collection_name} 失败: {e}")
                    continue
            
            return best_match or {'matched': False}
            
        except Exception as e:
            print(f"❌ 当前轮次搜索失败: {e}")
            return {'matched': False}
    
    def _remove_matched_fields(self, remaining_fields, matched_keywords):
        """从剩余字段中移除已匹配的字段"""
        try:
            updated_fields = []
            
            for field_info in remaining_fields:
                field_text = field_info.get('text', '').strip()
                
                # 检查当前字段是否在已匹配的关键词中
                is_matched = False
                for keyword in matched_keywords:
                    if keyword in field_text or field_text in keyword:
                        is_matched = True
                        break
                
                # 如果未匹配，保留在剩余字段中
                if not is_matched:
                    updated_fields.append(field_info)
            
            return updated_fields
            
        except Exception as e:
            print(f"❌ 移除匹配字段失败: {e}")
            return remaining_fields
    
    def _build_final_kb_context(self, matched_collections, all_matched_contexts):
        """构建最终的知识库上下文信息"""
        try:
            if not all_matched_contexts:
                return "📚 未找到相关知识库信息"
            
            context_parts = []
            context_parts.append("📚 逐步匹配知识库信息：\n")
            
            # 按匹配轮次组织信息
            for i, match_info in enumerate(all_matched_contexts, 1):
                collection = match_info['collection']
                context = match_info['context']
                matched_keywords = match_info['matched_keywords']
                iteration = match_info['iteration']
                
                context_parts.append(f"🔍 第{iteration}轮匹配 - 知识库: {collection}")
                context_parts.append(f"📝 匹配关键词: {', '.join(matched_keywords[:5])}")  # 只显示前5个
                context_parts.append(f"📋 相关信息:")
                context_parts.append(context)
                context_parts.append("-" * 50)
            
            # 添加匹配总结
            context_parts.append(f"\n📊 匹配总结:")
            context_parts.append(f"✅ 共匹配到 {len(set(matched_collections))} 个知识库集合")
            context_parts.append(f"🔗 涉及知识库: {', '.join(set(matched_collections))}")
            
            return '\n'.join(context_parts)
            
        except Exception as e:
            print(f"❌ 构建最终上下文失败: {e}")
            return "📚 知识库信息整理失败"
    
    def _format_kb_record(self, record):
        """格式化知识库记录为易读格式"""
        if isinstance(record, dict):
            formatted_items = []
            for key, value in record.items():
                if value and str(value).strip():
                    formatted_items.append(f"{key}: {value}")
            return " | ".join(formatted_items)
        else:
            return str(record)
    
    def _build_enhanced_kb_aware_prompt(self, html_content: str, kb_context: str, table_analysis: Dict, is_retry: bool = False) -> str:
        """构建增强的知识库感知AI提示"""
        
        # 分析结果摘要
        analysis_summary = f"""
📊 表格分析摘要：
• 表格类型: {table_analysis.get('table_type', '未知')}
• 总行数: {table_analysis.get('table_structure', {}).get('rows', 0)}
• 总列数: {table_analysis.get('table_structure', {}).get('cols', 0)}
• 识别字段: {', '.join(table_analysis.get('identified_fields', [])) if table_analysis.get('identified_fields') else '无'}
• 空白单元格数: {len(table_analysis.get('empty_cells', []))}
• 匹配置信度: {table_analysis.get('confidence_score', 0):.2f}"""
        
        # 空白单元格详情
        empty_cells_info = ""
        if table_analysis.get('empty_cells'):
            empty_cells_info = f"\n🎯 需要填充的空白单元格详情：\n"
            for i, cell in enumerate(table_analysis['empty_cells'][:10], 1):  # 限制显示数量
                adjacent = cell.get('adjacent_cells', {})
                context_info = []
                if adjacent.get('left'):
                    context_info.append(f"左侧: {adjacent['left']}")
                if adjacent.get('upper'):
                    context_info.append(f"上方: {adjacent['upper']}")
                context_str = f" ({', '.join(context_info)})" if context_info else ""
                empty_cells_info += f"{i}. {cell['position']}{context_str}\n"
        
        # 语义字段映射
        semantic_info = ""
        if table_analysis.get('semantic_fields'):
            semantic_info = f"\n🔍 智能字段映射：\n"
            for field, mapping in table_analysis['semantic_fields'].items():
                status = "需要填充" if mapping.get('needs_filling') else "已有数据"
                semantic_info += f"• {field}: {mapping['label_cell']['text']} → {status}\n"
        
        # 填充策略指导
        strategy_guide = f"""
💡 智能填充策略：
1. 优先级填充: 根据字段重要性和知识库匹配度决定填充顺序
2. 一致性检查: 确保填入的信息在逻辑上保持一致
3. 格式匹配: 保持与现有数据相同的格式风格
4. 空值处理: 知识库无对应信息时保持空白，不要猜测
5. 关联填充: 利用字段间的关联关系提高填充准确性
6. 空白优先: 当知识库中没有对应字段信息时，保持空白是正确选择"""
        
        # 如果是重试模式，添加额外指导
        retry_guide = ""
        if is_retry:
            retry_guide = f"""
⚠️ 重试模式特别注意：
1. 上次填充验证失败，请更加谨慎地评估每个填充内容
2. 优先选择与知识库信息高度匹配的内容
3. 避免填充不确定或可能不相关的内容
4. 确保填充的内容与表格上下文高度相关
5. 如果对某项内容不确定，宁愿保持空白
6. 重要：知识库中没有对应信息的字段保持空白是正确选择"""
        
        prompt = f"""
请根据以下知识库信息和表格分析结果，智能填充HTML表格中的空白单元格：

{kb_context}

{analysis_summary}

📋 当前表格HTML：
{html_content}

{semantic_info}
{empty_cells_info}

{strategy_guide}

{retry_guide}

📝 具体填充要求：
1. 仔细分析知识库信息，寻找与表格字段的精确匹配
2. 优先使用高相关性的知识库信息进行填充
3. 保持HTML表格结构和格式完全不变
4. 只填充确实为空且有足够信息支撑的单元格
5. 填充内容要与表格现有内容的格式风格保持一致
6. 如果知识库中没有对应的准确信息，保持单元格空白（这是正确做法）
7. 对于时间、日期等格式敏感的字段，保持统一格式
8. 返回完整的HTML表格代码，不要添加任何解释文字
9. 对已经有内容的单元格不要进行修改
10. 仅填入空白的<td>，避免覆盖已有内容
11. 重要原则：宁可保持空白，也不要填入不相关或不准确的信息

🎯 请返回填充后的完整表格HTML：
"""
        
        return prompt
    
    def _build_enhanced_kb_aware_prompt_with_feedback(self, html_content: str, kb_context: str, 
                                                     table_analysis: Dict, feedback: str, 
                                                     issues: List[Dict]) -> str:
        """构建包含验证反馈的知识库感知AI提示"""
        
        # 分析结果摘要
        analysis_summary = f"""
📊 表格分析摘要：
• 表格类型: {table_analysis.get('table_type', '未知')}
• 总行数: {table_analysis.get('table_structure', {}).get('rows', 0)}
• 总列数: {table_analysis.get('table_structure', {}).get('cols', 0)}
• 识别字段: {', '.join(table_analysis.get('identified_fields', [])) if table_analysis.get('identified_fields') else '无'}
• 空白单元格数: {len(table_analysis.get('empty_cells', []))}
• 匹配置信度: {table_analysis.get('confidence_score', 0):.2f}"""
        
        # 空白单元格详情
        empty_cells_info = ""
        if table_analysis.get('empty_cells'):
            empty_cells_info = f"\n🎯 需要填充的空白单元格详情：\n"
            for i, cell in enumerate(table_analysis['empty_cells'][:10], 1):  # 限制显示数量
                adjacent = cell.get('adjacent_cells', {})
                context_info = []
                if adjacent.get('left'):
                    context_info.append(f"左侧: {adjacent['left']}")
                if adjacent.get('upper'):
                    context_info.append(f"上方: {adjacent['upper']}")
                context_str = f" ({', '.join(context_info)})" if context_info else ""
                empty_cells_info += f"{i}. {cell['position']}{context_str}\n"
        
        # 语义字段映射
        semantic_info = ""
        if table_analysis.get('semantic_fields'):
            semantic_info = f"\n🔍 智能字段映射：\n"
            for field, mapping in table_analysis['semantic_fields'].items():
                status = "需要填充" if mapping.get('needs_filling') else "已有数据"
                semantic_info += f"• {field}: {mapping['label_cell']['text']} → {status}\n"
        
        # 验证反馈信息
        feedback_info = f"""
⚠️ 上次填充验证反馈：
{feedback}

🔍 具体问题点：
"""
        for i, issue in enumerate(issues[:5], 1):  # 限制显示数量
            feedback_info += f"{i}. 单元格: {issue.get('cell', '未知')}\n"
            feedback_info += f"   问题: {issue.get('issue', '未知')}\n"
            feedback_info += f"   建议: {issue.get('suggestion', '无')}\n\n"
        
        # 基于反馈的填充策略
        feedback_strategy = f"""
💡 基于反馈的改进策略：
1. 针对性修正: 根据上述反馈信息，重点修正有问题的单元格
2. 精确匹配: 优先选择与知识库信息高度匹配的内容
3. 上下文适配: 确保填充内容与表格整体上下文相符
4. 格式统一: 保持与表格现有内容相同的格式风格
5. 谨慎填充: 对于不确定的内容，宁愿保持空白
6. 关联检查: 确保相关字段之间的逻辑一致性
7. 空白优先: 当知识库中没有对应字段信息时，保持空白是正确选择"""
        
        prompt = f"""
请根据以下知识库信息、表格分析结果和验证反馈，重新智能填充HTML表格中的空白单元格：

{kb_context}

{analysis_summary}

📋 当前表格HTML：
{html_content}

{semantic_info}
{empty_cells_info}

{feedback_info}

{feedback_strategy}

📝 具体填充要求：
1. 仔细分析验证反馈，针对性地修正有问题的单元格
2. 根据反馈建议，优先选择更准确的知识库信息
3. 保持HTML表格结构和格式完全不变
4. 只填充确实为空且有足够信息支撑的单元格
5. 填充内容要与表格现有内容的格式风格保持一致
6. 如果知识库中没有对应的准确信息，保持单元格空白（这是正确做法）
7. 对于时间、日期等格式敏感的字段，保持统一格式
8. 返回完整的HTML表格代码，不要添加任何解释文字
9. 对已经有内容的单元格不要进行修改
10. 仅填入空白的<td>，避免覆盖已有内容
11. 特别注意避免上次验证中发现的同样问题
12. 重要原则：宁可保持空白，也不要填入不相关或不准确的信息

🎯 请返回填充后的完整表格HTML：
"""
        
        return prompt
    
    
    def _validate_filled_table(self, original_html: str, filled_html: str) -> bool:
        """验证AI填充结果的有效性"""
        try:
            from bs4 import BeautifulSoup
            
            # 解析原始和填充后的HTML
            original_soup = BeautifulSoup(original_html, 'html.parser')
            filled_soup = BeautifulSoup(filled_html, 'html.parser')
            
            original_table = original_soup.find('table')
            filled_table = filled_soup.find('table')
            
            if not original_table or not filled_table:
                print("❌ 验证失败: 缺少表格标签")
                return False
            
            # 检查表格结构是否一致
            original_rows = original_table.find_all('tr')
            filled_rows = filled_table.find_all('tr')
            
            if len(original_rows) != len(filled_rows):
                print(f"❌ 验证失败: 行数不匹配 (原始: {len(original_rows)}, 填充后: {len(filled_rows)})")
                return False
            
            # 检查每行的列数是否一致
            for i, (orig_row, filled_row) in enumerate(zip(original_rows, filled_rows)):
                orig_cells = orig_row.find_all(['td', 'th'])
                filled_cells = filled_row.find_all(['td', 'th'])
                
                if len(orig_cells) != len(filled_cells):
                    print(f"❌ 验证失败: 第{i+1}行列数不匹配")
                    return False
            
            # 检查是否有实际的填充
            original_text = original_soup.get_text(strip=True)
            filled_text = filled_soup.get_text(strip=True)
            
            if len(filled_text) <= len(original_text):
                print("⚠️ 警告: 似乎没有新内容被填入")
            else:
                print(f"✅ 验证通过: 新增内容 {len(filled_text) - len(original_text)} 字符")
            
            return True
            
        except Exception as e:
            print(f"❌ 验证过程出错: {e}")
            return False
    
    def _ai_validate_filled_table(self, original_html: str, filled_html: str, kb_context: str) -> Dict[str, Any]:
        """使用AI验证填充结果是否正确，并返回详细反馈"""
        try:
            print("🔍 调用AI验证填充结果...")
            
            # 构建验证提示
            validation_prompt = f"""
请验证以下表格填充结果是否正确，采用宽松的验证标准。

原始HTML表格：
{original_html}

检索到的知识库信息：
{kb_context}

填充后的HTML表格：
{filled_html}

验证要求（采用宽松标准，接受相关或相应关联的信息）：
1. 验证填充的内容是否与知识库中的对应字段信息完全一致或相关
2. 检查填充的字段是否与知识库中检索到的字段匹配或相关
3. 确认没有覆盖原有的非空内容
4. 对于知识库中没有直接对应信息的字段，如果填充了相关或相应关联的内容，可以接受
5. 检查填充内容的格式是否与知识库中的格式一致或合理相关

验证重点：
- 不仅接受完全匹配的字段，也接受相关或相应关联的内容
- 关注字段对应关系和信息一致性，同时允许合理的关联内容
- 不要过于严格地判断信息是否"完全匹配"
- 接受语义相关、逻辑关联或上下文适配的内容

请按以下JSON格式返回验证结果：
{{
    "is_valid": true/false,
    "feedback": "详细的反馈说明，指出哪些字段填充正确，哪些字段填充不正确，以及具体的不匹配之处。对于相关或关联内容，说明其关联性",
    "issues": [
        {{
            "cell": "单元格位置描述",
            "issue": "字段对应关系或信息不匹配的具体描述，或关联性不足的说明",
            "suggestion": "如何修正字段对应关系或信息匹配的建议，或如何增强关联性"
        }}
    ]
}}

请确保返回的是有效的JSON格式，不要添加其他解释文字。
"""
            
            # 使用LangChain进行AI调用
            from langchain_core.messages import HumanMessage, SystemMessage
            
            messages = [
                SystemMessage(content="你是一个专业的表格填充验证助手。你的任务是验证表格填充内容是否与知识库中的对应字段信息一致或相关。采用宽松的验证标准，不仅接受完全匹配的内容，也接受相关或相应关联的信息。关注字段对应关系和信息一致性的同时，允许合理的关联内容。"),
                HumanMessage(content=validation_prompt)
            ]
            
            # 使用LangChain进行验证
            ai_response = self.html_filling_client.langchain_llm.invoke(messages)
            response_text = ai_response.content if hasattr(ai_response, 'content') else str(ai_response)
            
            # 解析AI响应
            try:
                import json
                validation_result = json.loads(response_text.strip())
                
                if validation_result.get("is_valid", False):
                    print("✅ AI验证通过：填充结果正确")
                    print(f"📝 反馈: {validation_result.get('feedback', '')}")
                else:
                    print("❌ AI验证失败：填充结果不正确")
                    print(f"📝 反馈: {validation_result.get('feedback', '')}")
                    issues = validation_result.get('issues', [])
                    for i, issue in enumerate(issues[:3], 1):  # 只显示前3个问题
                        print(f"   问题{i}: {issue.get('issue', '')} - 建议: {issue.get('suggestion', '')}")
                
                return validation_result
                
            except json.JSONDecodeError:
                print(f"⚠️ AI验证响应格式异常，尝试简单解析: {response_text}")
                # 如果JSON解析失败，尝试简单判断
                if "true" in response_text.lower():
                    return {"is_valid": True, "feedback": "验证通过，但响应格式异常", "issues": []}
                else:
                    return {"is_valid": False, "feedback": "验证失败，响应格式异常", "issues": []}
                
        except Exception as e:
            print(f"❌ AI验证过程出错: {e}")
            return {"is_valid": False, "feedback": f"验证过程出错: {e}", "issues": []}
    
    def _analyze_html_table(self, html_content: str) -> Dict:
        """分析HTML表格结构"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            table = soup.find('table')
            
            if not table:
                return {}
            
            rows = table.find_all('tr')
            table_info = {
                'rows': len(rows),
                'max_cols': 0,
                'empty_cells': 0,
                'total_cells': 0
            }
            
            for row in rows:
                cells = row.find_all(['td', 'th'])
                cols = sum(int(cell.get('colspan', 1)) for cell in cells)
                table_info['max_cols'] = max(table_info['max_cols'], cols)
                
                for cell in cells:
                    table_info['total_cells'] += 1
                    if not cell.get_text(strip=True):
                        table_info['empty_cells'] += 1
            
            return table_info
            
        except Exception:
            return {}
    
    def _convert_html_to_xml(self, html_content: str, original_xml: str) -> str:
        """使用AI将填入信息的HTML转换为Word XML格式"""
        try:
            print("🤖 使用AI进行HTML到XML转换")
            
            # 直接调用AI转换
            return self._ai_convert_html_to_xml(html_content, original_xml)
                
        except Exception as e:
            print(f"❌ AI HTML到XML转换失败: {e}")
            # 如果AI转换失败，返回原始XML以保持文档完整性
            print("⚠️ 使用原始XML以保持文档完整性")
            return original_xml
    
    def _ai_convert_html_to_xml(self, html_content: str, original_xml: str) -> str:
        """使用AI将HTML转换为XML"""
        try:
            # 构建AI转换提示
            prompt = self._build_html_to_xml_prompt(html_content, original_xml)
            
            # 使用LangChain进行AI调用
            from langchain_core.messages import HumanMessage, SystemMessage
            
            messages = [
                SystemMessage(content="你是一个专业的文档格式转换专家。你需要将HTML表格转换为Word XML格式，严格按照提供的原始XML模板结构进行转换。牢记xml的格式，以<w:tbl>开头，</w:tbl>结尾。"),
                HumanMessage(content=prompt)
            ]

            # 使用LangChain进行XML转换
            print("⚡ 使用LangChain进行HTML到XML转换...")
            ai_response = self.xml_conversion_client.langchain_llm.invoke(messages)
            response_text = ai_response.content if hasattr(ai_response, 'content') else str(ai_response)
   
            # 验证AI返回的XML是否有效  
            if response_text:
                # 提取XML内容
                xml_content = self._extract_xml_from_response(response_text)
                if xml_content:
                    print("✅ AI成功转换HTML到XML")
                    return xml_content
             
            print("⚠️ AI转换失败，返回原始XML")
            return original_xml
            
        except Exception as e:
            print(f"❌ AI转换HTML到XML失败: {e}")
            return original_xml
    
    def _build_html_to_xml_prompt(self, html_content: str, original_xml: str) -> str:
        """构建HTML到XML转换的AI提示"""
        prompt = f"""
请将以下HTML表格转换为Word XML格式，严格按照原始XML的结构和样式：

📄 原始XML模板：
{original_xml}

📋 需要转换的HTML表格：
{html_content}

🎯 转换要求：
1. 严格保持原始XML的结构、命名空间和属性
2. 将HTML表格内容映射到XML的对应位置
3. 保持所有单元格的跨行跨列属性
4. 保持表格样式和格式设置
5. 根据html按照原始xml的结构进行转换为xml
6. 直接返回完整的XML代码，不要包含任何解释文字

请返回转换后的完整Word XML表格：
"""
        return prompt
    
    def _extract_xml_from_response(self, response: str) -> str:
        """从AI响应中提取XML内容"""
        try:
            # 查找XML表格内容
            import re
            xml_content = None
            
            # 首先尝试匹配 w:tbl 标签
            xml_match = re.search(r'<w:tbl[^>]*>.*?</w:tbl>', response, re.DOTALL)
            if xml_match:
                xml_content = xml_match.group(0)
            
            # 如果没有找到w:tbl，尝试查找ns0:tbl等其他命名空间前缀的表格
            if not xml_content:
                ns_match = re.search(r'<ns\d*:tbl[^>]*>.*?</ns\d*:tbl>', response, re.DOTALL)
                if ns_match:
                    xml_content = ns_match.group(0)
            
            # 如果没有找到完整表格，查找XML代码块
            if not xml_content:
                code_match = re.search(r'```xml\s*(.*?)\s*```', response, re.DOTALL)
                if code_match:
                    potential_xml = code_match.group(1).strip()
                    if '<w:tbl' in potential_xml or '<ns' in potential_xml:
                        xml_content = potential_xml
            
            # 直接查找表格标签
            if not xml_content:
                if '<w:tbl' in response:
                    start_idx = response.find('<w:tbl')
                    end_idx = response.rfind('</w:tbl>') + 8
                    if start_idx != -1 and end_idx != -1:
                        xml_content = response[start_idx:end_idx]
                elif '<ns' in response and ':tbl' in response:
                    # 查找带有其他命名空间前缀的表格
                    for i in range(10):  # 支持ns0到ns9
                        ns_prefix = f'ns{i}'
                        if f'<{ns_prefix}:tbl' in response:
                            start_idx = response.find(f'<{ns_prefix}:tbl')
                            end_idx = response.rfind(f'</{ns_prefix}:tbl>') + len(f'</{ns_prefix}:tbl>')
                            if start_idx != -1 and end_idx != -1:
                                xml_content = response[start_idx:end_idx]
                                break
            
            # 如果找到了XML内容，标准化命名空间
            if xml_content:
                print("🔧 对提取的XML进行命名空间标准化...")
                xml_content = self.xml_processor.normalize_xml_namespace(xml_content)
                return xml_content
            
            return None
            
        except Exception as e:
            print(f"提取XML内容失败: {e}")
            return None
    
    def _modify_docx(self, processed_tables: List[Dict]) -> str:
        """修改DOCX文件，在XML中查找并替换表格"""
        try:
            import zipfile
            from xml.etree import ElementTree as ET
            import re
            
            # 确定输出文件路径
            if self.output_path:
                output_file = self.output_path
            else:
                # 默认保存在原文件同目录
                base_name = Path(self.docx_file).stem
                output_file = str(Path(self.docx_file).parent / f"{base_name}_智能填充.docx")
            
            # 复制原文件
            shutil.copy2(self.docx_file, output_file)
            
            # 读取文档内容
            with zipfile.ZipFile(output_file, 'r') as docx_zip:
                with docx_zip.open('word/document.xml') as doc_file:
                    doc_content = doc_file.read().decode('utf-8')
            
            print(f"📝 开始替换 {len(processed_tables)} 个表格的XML...")
            
            # 基于XML结构进行替换
            for i, table in enumerate(processed_tables):
                table_index = table.get('index', i + 1)
                original_xml = table.get('original_xml', '')
                new_xml = table.get('new_xml', '')
                
                if not original_xml or not new_xml:
                    print(f"⚠️ 表格 {table_index} 缺少XML数据，跳过")
                    continue
                
                try:
                    # 在文档中查找并替换原始表格XML
                    # 移除命名空间以进行匹配
                    original_clean = self._clean_xml_for_matching(original_xml)
                    
                    # 在文档中查找对应的表格
                    if original_clean in doc_content:
                        doc_content = doc_content.replace(original_clean, new_xml, 1)
                        print(f"✅ 表格 {table_index} XML已成功替换")
                    else:
                        # 尝试使用正则表达式查找表格
                        success = self._replace_table_by_pattern(doc_content, original_xml, new_xml, table_index)
                        if success:
                            doc_content = success
                            print(f"✅ 表格 {table_index} XML已通过模式匹配替换")
                        else:
                            print(f"⚠️ 表格 {table_index} XML替换失败，未找到匹配项")
                            
                except Exception as e:
                    print(f"❌ 表格 {table_index} XML替换出错: {e}")
                    continue
            
            # 写回文档
            with zipfile.ZipFile(output_file, 'w', zipfile.ZIP_DEFLATED) as new_zip:
                with zipfile.ZipFile(self.docx_file, 'r') as orig_zip:
                    for item in orig_zip.infolist():
                        if item.filename == 'word/document.xml':
                            new_zip.writestr(item, doc_content.encode('utf-8'))
                        else:
                            new_zip.writestr(item, orig_zip.read(item.filename))
            
            print(f"📄 文档已保存到: {output_file}")
            return output_file
            
        except Exception as e:
            raise Exception(f"修改DOCX失败: {str(e)}")
    
    def _clean_xml_for_matching(self, xml_content: str) -> str:
        """清理XML以便进行匹配"""
        import re
        # 移除多余的空白和换行
        cleaned = re.sub(r'\s+', ' ', xml_content.strip())
        return cleaned
    
    def _replace_table_by_pattern(self, doc_content: str, original_xml: str, new_xml: str, table_index: int) -> str:
        """使用模式匹配替换表格"""
        try:
            import re
            # 尝试从原始XML中提取关键特征进行匹配
            # 这里可以根据需要添加更复杂的匹配逻辑
            
            # 简单的基于表格标签的替换
            table_pattern = r'<w:tbl[^>]*>.*?</w:tbl>'
            matches = list(re.finditer(table_pattern, doc_content, re.DOTALL))
            
            if table_index <= len(matches):
                # 替换对应索引的表格
                match = matches[table_index - 1]
                new_content = doc_content[:match.start()] + new_xml + doc_content[match.end():]
                return new_content
            
            return None
            
        except Exception as e:
            print(f"模式匹配替换失败: {e}")
            return None
    



if __name__ == '__main__':
    print("处理线程模块加载成功")
