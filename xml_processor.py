"""
XML处理器 - XML解析、清理和标签统一化处理
支持DOCX表格XML的标准化和修复功能
"""

import re
import json
from typing import Optional, Dict, List, Any
from lxml import etree


class XMLProcessor:
    """XML处理器类"""
    
    def __init__(self):
        """初始化XML处理器"""
        self.namespace_map = {
            "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        }
    
    def parse_xml_content(self, xml_content: str):
        """
        解析XML内容
        Args:
            xml_content: XML字符串内容
        Returns:
            XML根元素或None
        """
        try:
            # 解析XML
            parser = etree.XMLParser(recover=True)
            root = etree.fromstring(xml_content.encode('utf-8'), parser)
            return root
        except Exception as e:
            print(f"❌ XML解析失败: {e}")
            return None
    
    def analyze_document_structure(self, xml_root) -> Dict[str, Any]:
        """
        分析文档结构
        Args:
            xml_root: XML根元素
        Returns:
            Dict: 分析结果
        """
        try:
            # 查找所有表格
            nsmap = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            tables = xml_root.xpath('.//w:tbl', namespaces=nsmap)
            
            return {
                'table_count': len(tables),
                'total_elements': len(xml_root.xpath('.//*')),
                'has_tables': len(tables) > 0
            }
        except Exception as e:
            print(f"❌ 分析文档结构失败: {e}")
            return {'table_count': 0, 'total_elements': 0, 'has_tables': False}
    
    def normalize_xml_namespace(self, xml_str: str) -> str:
        """
        统一XML标签的命名空间前缀为w:
        Args:
            xml_str: 输入的XML字符串
        Returns:
            str: 标签统一后的XML字符串
        """
        try:
            if not xml_str:
                return xml_str
                
            print("🔧 开始统一XML命名空间标签...")
            original_length = len(xml_str)
            
            # 替换所有的ns0:标签为w:标签
            # 处理开标签 <ns0:xxx> -> <w:xxx>
            xml_str = re.sub(r'<ns0:', '<w:', xml_str)
            # 处理闭标签 </ns0:xxx> -> </w:xxx>
            xml_str = re.sub(r'</ns0:', '</w:', xml_str)
            # 处理自闭合标签中的属性 ns0:attr -> w:attr
            xml_str = re.sub(r'\sns0:', ' w:', xml_str)
            
            # 替换命名空间声明
            xml_str = re.sub(r'xmlns:ns0=', 'xmlns:w=', xml_str)
            
            # 处理其他可能的命名空间前缀（ns1, ns2等）
            for i in range(10):  # 处理ns0到ns9
                ns_prefix = f'ns{i}'
                xml_str = re.sub(f'<{ns_prefix}:', '<w:', xml_str)
                xml_str = re.sub(f'</{ns_prefix}:', '</w:', xml_str)
                xml_str = re.sub(f'\\s{ns_prefix}:', ' w:', xml_str)
                xml_str = re.sub(f'xmlns:{ns_prefix}=', 'xmlns:w=', xml_str)
            
            # 确保命名空间声明正确
            if 'xmlns:w=' not in xml_str and '<w:' in xml_str:
                # 如果有w:标签但没有命名空间声明，添加它
                if '<w:tbl' in xml_str:
                    xml_str = xml_str.replace('<w:tbl', '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"', 1)
            
            new_length = len(xml_str)
            if new_length != original_length:
                print(f"✅ XML命名空间统一完成: {original_length} -> {new_length} 字符")
            else:
                print("ℹ️  XML命名空间无需调整")
                
            return xml_str
            
        except Exception as e:
            print(f"❌ 统一XML命名空间时出错: {e}")
            return xml_str
    
    def extract_xml_simple(self, response: str) -> Optional[str]:
        """
        简单提取XML内容，支持修复截断的XML
        Args:
            response: AI响应内容
        Returns:
            Optional[str]: 提取的XML内容
        """
        try:
            content = response.strip()
            
            # 移除可能的格式标记
            if content.startswith('```xml'):
                content = content[6:]
            if content.startswith('```'):
                content = content[3:]
            if content.endswith('```'):
                content = content[:-3]
            
            content = content.strip()
            
            # 查找XML开始和结束
            start_patterns = [r'<w:tbl[^>]*>', r'<ns\d*:tbl[^>]*>']
            end_patterns = [r'</w:tbl>', r'</ns\d*:tbl>']
            
            start_pos = -1
            end_pos = -1
            
            # 查找开始位置
            for pattern in start_patterns:
                match = re.search(pattern, content)
                if match:
                    start_pos = match.start()
                    break
            
            # 查找结束位置
            for pattern in end_patterns:
                matches = list(re.finditer(pattern, content))
                if matches:
                    end_pos = matches[-1].end()  # 使用最后一个匹配
                    break
            
            if start_pos >= 0:
                if end_pos > start_pos:
                    # 找到完整的XML
                    extracted = content[start_pos:end_pos]
                    print(f"✅ 提取完整XML: {len(extracted)} 字符")
                    return extracted
                else:
                    # 只找到开始标签，尝试修复
                    print("⚠️ XML可能被截断，尝试修复...")
                    extracted = content[start_pos:]
                    
                    # 如果没有结束标签，添加一个
                    if '</w:tbl>' not in extracted and '</ns' not in extracted:
                        extracted += '</w:tbl>'
                    
                    print(f"🔧 修复后XML: {len(extracted)} 字符")
                    return extracted
            else:
                print("❌ 未找到有效的XML开始标签")
                return None
                
        except Exception as e:
            print(f"❌ 提取XML时出错: {e}")
            return None
    
    def clean_and_validate_xml(self, xml_content: str) -> Optional[str]:
        """
        清理和验证XML内容
        Args:
            xml_content: 输入的XML内容
        Returns:
            Optional[str]: 清理后的有效XML
        """
        try:
            if not xml_content or not isinstance(xml_content, str):
                return None
            
            # 统一命名空间
            xml_content = self.normalize_xml_namespace(xml_content)
            
            # 基础清理
            xml_content = xml_content.strip()
            
            # 修复常见的XML问题
            xml_content = self._fix_common_xml_issues(xml_content)
            
            # 验证XML格式
            if self._validate_xml_structure(xml_content):
                print(f"✅ XML验证成功: {len(xml_content)} 字符")
                return xml_content
            else:
                print("❌ XML验证失败")
                return None
                
        except Exception as e:
            print(f"❌ 清理验证XML时出错: {e}")
            return None
    
    def _fix_common_xml_issues(self, xml_str: str) -> str:
        """修复常见的XML问题"""
        try:
            # 移除重复的命名空间声明
            xml_str = re.sub(r'(xmlns:w="[^"]*")\s+\1+', r'\1', xml_str)
            
            # 修复不完整的标签
            if not xml_str.strip().endswith('</w:tbl>'):
                if '<w:tbl' in xml_str:
                    xml_str = xml_str.rstrip() + '</w:tbl>'
            
            # 移除多余的空格和换行
            xml_str = re.sub(r'\s+', ' ', xml_str)
            xml_str = xml_str.replace('> <', '><')
            
            return xml_str
            
        except Exception as e:
            print(f"❌ 修复XML问题时出错: {e}")
            return xml_str
    
    def _validate_xml_structure(self, xml_str: str) -> bool:
        """验证XML结构是否有效"""
        try:
            # 使用lxml验证
            etree.fromstring(xml_str.encode('utf-8'))
            return True
        except Exception as e:
            print(f"⚠️ XML结构验证失败: {e}")
            # 进行基础的标签匹配检查
            return self._basic_tag_validation(xml_str)
    
    def _basic_tag_validation(self, xml_str: str) -> bool:
        """基础的标签匹配验证"""
        try:
            # 检查基本的开始和结束标签
            if '<w:tbl' not in xml_str or '</w:tbl>' not in xml_str:
                return False
            
            # 简单的标签平衡检查
            start_tags = len(re.findall(r'<w:\w+', xml_str))
            end_tags = len(re.findall(r'</w:\w+>', xml_str))
            
            # 允许一定的误差（自闭合标签等）
            if abs(start_tags - end_tags) <= 2:
                return True
            
            return False
            
        except Exception:
            return False
    
    def check_xml_size_issues(self, xml_content: str) -> Dict[str, Any]:
        """
        检查XML大小相关问题
        Args:
            xml_content: XML内容
        Returns:
            Dict: 诊断结果
        """
        try:
            size_info = {
                'total_size': len(xml_content),
                'issues': [],
                'recommendations': []
            }
            
            # 检查总大小
            if size_info['total_size'] > 1000000:  # 1MB
                size_info['issues'].append(f'文件过大: {size_info["total_size"]/1024:.1f}KB')
                size_info['recommendations'].append('考虑分块处理或简化XML结构')
            
            # 检查重复内容
            lines = xml_content.split('\n')
            if len(lines) > 100:
                unique_lines = set(lines)
                duplicate_ratio = 1 - len(unique_lines) / len(lines)
                if duplicate_ratio > 0.3:
                    size_info['issues'].append(f'重复内容过多: {duplicate_ratio:.1%}')
                    size_info['recommendations'].append('清理重复的XML标签和内容')
            
            # 检查行平均大小
            if lines:
                avg_row_size = size_info['total_size'] / len(lines)
                if avg_row_size > 10000:  # 平均每行超过10KB
                    size_info['issues'].append(f'平均行大小过大: {avg_row_size:.0f} 字符/行')
                    size_info['recommendations'].append('检查是否有行包含过多数据或格式信息')
            
            return size_info
            
        except Exception as e:
            return {
                'total_size': len(xml_content),
                'issues': [f'诊断过程出错: {e}'],
                'recommendations': ['建议手动检查XML内容']
            }
    
    def clean_oversized_xml(self, xml_content: str) -> str:
        """
        清理过大的XML内容
        Args:
            xml_content: 输入的XML内容
        Returns:
            str: 清理后的XML内容
        """
        try:
            print("🧹 开始清理过大的XML...")
            
            # 移除多余的空白字符
            xml_content = re.sub(r'\s+', ' ', xml_content)
            
            # 移除重复的属性
            xml_content = re.sub(r'(\w+="[^"]*")\s+\1+', r'\1', xml_content)
            
            # 合并相邻的相同标签
            xml_content = re.sub(r'</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>', '</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>', xml_content)
            
            print(f"🧹 XML清理完成: 原大小 -> {len(xml_content)} 字符")
            return xml_content
            
        except Exception as e:
            print(f"❌ 清理XML时出错: {e}")
            return xml_content

    def split_table_into_chunks(self, table_xml: str, chunk_size: int = 15000) -> List[str]:
        """
        将大表格分块处理
        Args:
            table_xml: 表格XML字符串
            chunk_size: 每块的最大字符数
        Returns:
            List[str]: 分块后的XML列表
        """
        try:
            if len(table_xml) <= chunk_size:
                return [table_xml]  # 不需要分块
            
            print(f"📦 开始分块处理，原表格大小: {len(table_xml):,} 字符，目标块大小: {chunk_size:,} 字符")
            
            # 提取表格头部（tbl开始标签和可能的表格属性，包括命名空间）
            tbl_start_match = re.search(r'(<w:tbl[^>]*>.*?</w:tblPr>)', table_xml, re.DOTALL)
            if not tbl_start_match:
                # 如果没有找到tblPr，尝试只匹配tbl标签
                tbl_start_match = re.search(r'(<w:tbl[^>]*>)', table_xml)
                tbl_header = tbl_start_match.group(1) if tbl_start_match else '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            else:
                tbl_header = tbl_start_match.group(1)
            
            # 确保表格头部包含命名空间声明
            if 'xmlns:w=' not in tbl_header:
                tbl_header = tbl_header.replace('<w:tbl', '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"', 1)
            
            # 提取表格结束标签
            tbl_end = '</w:tbl>'
            
            # 提取所有行
            row_pattern = r'<w:tr[^>]*>.*?</w:tr>'
            rows = re.findall(row_pattern, table_xml, re.DOTALL)
            
            if not rows:
                print("❌ 未找到表格行，返回原表格")
                return [table_xml]
            
            print(f"📊 找到 {len(rows)} 行数据")
            
            chunks = []
            current_chunk_rows = []
            current_chunk_size = len(tbl_header) + len(tbl_end)
            
            for i, row in enumerate(rows):
                row_size = len(row)
                
                # 如果添加这一行会超过块大小限制，且当前块不为空，则开始新块
                if current_chunk_size + row_size > chunk_size and current_chunk_rows:
                    # 完成当前块
                    chunk_xml = tbl_header + ''.join(current_chunk_rows) + tbl_end
                    chunks.append(chunk_xml)
                    print(f"📦 创建第 {len(chunks)} 块: {len(current_chunk_rows)} 行, {len(chunk_xml):,} 字符")
                    
                    # 开始新块
                    current_chunk_rows = [row]
                    current_chunk_size = len(tbl_header) + len(tbl_end) + row_size
                else:
                    # 添加到当前块
                    current_chunk_rows.append(row)
                    current_chunk_size += row_size
            
            # 处理最后一块
            if current_chunk_rows:
                chunk_xml = tbl_header + ''.join(current_chunk_rows) + tbl_end
                chunks.append(chunk_xml)
                print(f"📦 创建第 {len(chunks)} 块: {len(current_chunk_rows)} 行, {len(chunk_xml):,} 字符")
            
            print(f"✅ 分块完成: {len(rows)} 行 -> {len(chunks)} 块")
            return chunks
            
        except Exception as e:
            print(f"❌ 分块处理失败: {e}")
            return [table_xml]
    
    def merge_table_chunks(self, chunk_results: List[str]) -> str:
        """
        合并分块处理的结果
        Args:
            chunk_results: 处理后的分块结果列表
        Returns:
            str: 合并后的完整表格XML
        """
        try:
            if not chunk_results:
                return ""
            
            if len(chunk_results) == 1:
                return chunk_results[0]
            
            print(f"🔧 开始合并 {len(chunk_results)} 个分块结果...")
            
            # 提取第一个块的表格头部
            first_chunk = chunk_results[0]
            tbl_start_match = re.search(r'(<w:tbl[^>]*>.*?</w:tblPr>)', first_chunk, re.DOTALL)
            if not tbl_start_match:
                # 如果没有找到tblPr，尝试只匹配tbl标签
                tbl_start_match = re.search(r'(<w:tbl[^>]*>)', first_chunk)
                tbl_header = tbl_start_match.group(1) if tbl_start_match else '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            else:
                tbl_header = tbl_start_match.group(1)
            
            # 确保表格头部包含命名空间声明
            if 'xmlns:w=' not in tbl_header:
                tbl_header = tbl_header.replace('<w:tbl', '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"', 1)
            
            # 收集所有块的行数据
            all_rows = []
            row_pattern = r'<w:tr[^>]*>.*?</w:tr>'
            
            for i, chunk in enumerate(chunk_results):
                if chunk:  # 跳过空结果
                    rows = re.findall(row_pattern, chunk, re.DOTALL)
                    all_rows.extend(rows)
                    print(f"📊 从第 {i+1} 块提取了 {len(rows)} 行")
            
            # 合并成完整表格
            merged_table = tbl_header + ''.join(all_rows) + '</w:tbl>'
            
            print(f"✅ 合并完成: {len(chunk_results)} 块 -> {len(all_rows)} 行, {len(merged_table):,} 字符")
            return merged_table
            
        except Exception as e:
            print(f"❌ 合并分块结果失败: {e}")
            # 返回第一个非空结果作为备用
            for chunk in chunk_results:
                if chunk:
                    return chunk
            return ""


# 创建全局实例供其他模块使用
xml_processor = XMLProcessor()
