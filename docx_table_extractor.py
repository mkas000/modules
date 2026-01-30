#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
DOCX表格提取器模块
用于从Word文档中提取表格并转换为HTML格式
使用mammoth.js进行转换
"""

import re
import subprocess
import os
import zipfile
from typing import Dict, List
from xml.etree import ElementTree as ET

# 导入表格结构修复器
try:
    # 相对导入（作为模块使用时）
    from .table_structure_fixer import TableStructureFixer
except ImportError:
    # 绝对导入（直接运行时）
    from table_structure_fixer import TableStructureFixer


class DocxTableExtractor:
    """DOCX表格提取器 - 使用mammoth.js"""
    
    def __init__(self, table_fixer=None):
        self.table_fixer = table_fixer if table_fixer else TableStructureFixer()  # 使用表格修复器
    
    def extract_tables_from_docx(self, docx_file: str) -> List[Dict]:
        """从DOCX文件中提取所有表格（包含XML和HTML）"""

        # 先提取XML表格
        xml_tables = self._extract_xml_tables(docx_file)
        
        # 再使用mammoth.js提取HTML
        html_tables = self._extract_tables_with_mammoth(docx_file)
        
        # 合并XML和HTML数据
        return self._merge_xml_html_tables(xml_tables, html_tables)
    
    def _extract_tables_with_mammoth(self, docx_file: str) -> List[Dict]:
        """使用mammoth.js从DOCX文件中提取表格"""
        tables = []
        
        try:
            # 调用mammoth.js转换器
            html_content = self._convert_docx_to_html_with_mammoth(docx_file)
            
            if not html_content:
                raise Exception("mammoth.js转换失败，返回空内容")
            
            # 从HTML中提取表格
            table_pattern = r'<table[^>]*>.*?</table>'
            table_matches = re.finditer(table_pattern, html_content, re.DOTALL | re.IGNORECASE)
            
            for i, match in enumerate(table_matches):
                table_html = match.group(0)
                
                # 使用表格结构修复器修复HTML
                try:
                    original_html = table_html
                    table_html = self.table_fixer.fix_table_structure(table_html)
                    print(f"表格 {i+1} 结构已修复")
                except Exception as e:
                    print(f"表格 {i+1} 修复失败: {e}")
                    table_html = original_html  # 使用原始HTML
                
                # 统计行列数
                row_count = self._count_html_table_rows(table_html)
                col_count = self._count_html_table_columns(table_html)
                
                table_info = {
                    'index': i + 1,
                    'xml_content': '',  # 将在合并时填充
                    'html_content': table_html,
                    'row_count': row_count,
                    'col_count': col_count,
                    'start_pos': match.start(),
                    'end_pos': match.end(),
                    'conversion_method': 'mammoth'
                }
                tables.append(table_info)
                
            return tables
                
        except Exception as e:
            raise Exception(f"mammoth.js转换失败: {str(e)}")

    def _convert_docx_to_html_with_mammoth(self, docx_file: str) -> str:
        """使用mammoth.js将DOCX转换为HTML"""
        try:
            # 获取当前脚本目录
            script_dir = os.path.dirname(os.path.abspath(__file__))
            converter_script = os.path.join(script_dir, 'docx_to_html_converter.js')
            
            # 检查转换器脚本是否存在
            if not os.path.exists(converter_script):
                raise Exception(f"mammoth转换器脚本不存在: {converter_script}")
            
            # 调用Node.js脚本
            result = subprocess.run(
                ['node', converter_script, docx_file],
                capture_output=True,
                text=True,
                encoding='utf-8'
            )
            
            if result.returncode != 0:
                error_msg = result.stderr.strip() if result.stderr else "未知错误"
                raise Exception(f"mammoth.js转换失败: {error_msg}")
            
            html_content = result.stdout.strip()
            
            if not html_content:
                raise Exception("mammoth.js返回空内容")
            
            return html_content
            
        except subprocess.CalledProcessError as e:
            raise Exception(f"调用mammoth.js失败: {str(e)}")
        except Exception as e:
            raise Exception(f"mammoth.js转换错误: {str(e)}")
    
    def _count_html_table_rows(self, html_table: str) -> int:
        """统计HTML表格的行数"""
        try:
            # 匹配<tr>标签
            tr_pattern = r'<tr[^>]*>.*?</tr>'
            matches = re.findall(tr_pattern, html_table, re.DOTALL | re.IGNORECASE)
            return len(matches)
        except Exception:
            return 0
    
    def _count_html_table_columns(self, html_table: str) -> int:
        """统计HTML表格的列数"""
        try:
            # 找到第一行
            first_row_pattern = r'<tr[^>]*>(.*?)</tr>'
            first_row_match = re.search(first_row_pattern, html_table, re.DOTALL | re.IGNORECASE)
            
            if not first_row_match:
                return 0
            
            first_row_content = first_row_match.group(1)
            
            # 统计<td>和<th>标签，考虑colspan属性
            cell_pattern = r'<(td|th)([^>]*?)>(.*?)</\1>'
            cell_matches = re.findall(cell_pattern, first_row_content, re.DOTALL | re.IGNORECASE)
            
            total_cols = 0
            for tag, attrs, content in cell_matches:
                # 检查colspan属性
                colspan_match = re.search(r'colspan\s*=\s*["\']?(\d+)', attrs, re.IGNORECASE)
                if colspan_match:
                    total_cols += int(colspan_match.group(1))
                else:
                    total_cols += 1
            
            return total_cols
            
        except Exception:
            return 0
    
    def _extract_xml_tables(self, docx_file: str) -> List[Dict]:
        """从DOCX文件中提取表格XML"""
        xml_tables = []
        
        try:
            with zipfile.ZipFile(docx_file, 'r') as docx_zip:
                # 读取document.xml
                document_xml = docx_zip.read('word/document.xml').decode('utf-8')
                
                # 解析XML
                root = ET.fromstring(document_xml)
                
                # 定义命名空间
                ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                
                # 查找所有表格
                tables = root.findall('.//w:tbl', ns)
                
                for i, table in enumerate(tables):
                    # 将表格转换为字符串
                    table_xml = ET.tostring(table, encoding='unicode')
                    
                    xml_tables.append({
                        'index': i + 1,
                        'xml_content': table_xml,
                        'row_count': len(table.findall('.//w:tr', ns)),
                        'col_count': self._count_xml_columns(table, ns)
                    })
                    
        except Exception as e:
            print(f"⚠️ XML提取失败: {e}")
            # 返回空列表，不影响mammoth.js提取
            
        return xml_tables
    
    def _count_xml_columns(self, table_element, ns):
        """统计XML表格的列数"""
        try:
            # 找到第一行
            first_row = table_element.find('.//w:tr', ns)
            if first_row is None:
                return 0
            
            # 统计单元格数量，考虑gridSpan
            cells = first_row.findall('.//w:tc', ns)
            total_cols = 0
            
            for cell in cells:
                # 查找gridSpan属性
                grid_span = cell.find('.//w:gridSpan', ns)
                if grid_span is not None:
                    span_val = grid_span.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val')
                    if span_val:
                        total_cols += int(span_val)
                    else:
                        total_cols += 1
                else:
                    total_cols += 1
                    
            return total_cols
        except Exception:
            return 0
    
    def _merge_xml_html_tables(self, xml_tables: List[Dict], html_tables: List[Dict]) -> List[Dict]:
        """合并XML和HTML表格数据"""
        merged_tables = []
        
        # 确保两个列表长度一致
        max_count = max(len(xml_tables), len(html_tables))
        
        for i in range(max_count):
            # 获取对应的XML和HTML数据
            xml_data = xml_tables[i] if i < len(xml_tables) else {}
            html_data = html_tables[i] if i < len(html_tables) else {}
            
            # 合并数据，HTML数据为主，XML数据补充
            merged_table = {
                'index': html_data.get('index', xml_data.get('index', i + 1)),
                'xml_content': xml_data.get('xml_content', ''),
                'html_content': html_data.get('html_content', ''),
                'row_count': html_data.get('row_count', xml_data.get('row_count', 0)),
                'col_count': html_data.get('col_count', xml_data.get('col_count', 0)),
                'start_pos': html_data.get('start_pos', 0),
                'end_pos': html_data.get('end_pos', 0),
                'conversion_method': html_data.get('conversion_method', 'hybrid')
            }
            
            merged_tables.append(merged_table)
            
        print(f"📊 成功合并 {len(merged_tables)} 个表格（XML+HTML）")


        return merged_tables


if __name__ == '__main__':
    print("DOCX表格提取器模块加载成功 - 支持XML+HTML提取")
