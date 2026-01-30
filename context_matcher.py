"""
知识库上下文匹配器 - 智能匹配知识库内容
支持按集合评分和最佳匹配选择功能
"""

import json
from typing import Dict, List, Optional, Any
from knowledge_base import KnowledgeDatabase
from table_analyzer import TableAnalyzer


class ContextMatcher:
    """知识库上下文匹配器"""
    
    def __init__(self, kb: KnowledgeDatabase, table_analyzer: TableAnalyzer):
        """
        初始化上下文匹配器
        Args:
            kb: 知识库实例
            table_analyzer: 表格分析器实例
        """
        self.kb = kb
        self.table_analyzer = table_analyzer
        self.kb_available = self._check_kb_availability()
    
    def _check_kb_availability(self) -> bool:
        """检查知识库可用性"""
        try:
            collections = self.kb.get_all_collections()
            return len(collections) > 0
        except Exception:
            return False
    
    
    def _extract_numbers(self, text: str) -> List[str]:
        """
        从文本中提取数字
        Args:
            text: 输入文本
        Returns:
            List[str]: 数字列表
        """
        import re
        # 匹配4位数字（年份）和其他数字
        numbers = re.findall(r'\d{4}|\d+', text)
        return numbers
    
    def _split_words(self, text: str) -> List[str]:
        """
        分割文本为词汇
        Args:
            text: 输入文本
        Returns:
            List[str]: 词汇列表
        """
        import re
        # 使用正则表达式分割中英文词汇
        words = re.findall(r'[\u4e00-\u9fff]+|[a-zA-Z]+|\d+', text)
        return [w for w in words if len(w) > 1]  # 过滤单字符
    
    def _calculate_similarity(self, s1: str, s2: str) -> float:
        """
        计算两个字符串的相似度
        Args:
            s1: 字符串1
            s2: 字符串2
        Returns:
            float: 相似度（0-1）
        """
        if not s1 or not s2:
            return 0.0
        
        # 简化相似度计算：公共字符比例
        s1_chars = list(s1)
        s2_chars = list(s2)
        common_chars = 0
        
        for char in s1_chars:
            if char in s2_chars:
                s2_chars.remove(char)
                common_chars += 1
        
        return (2.0 * common_chars) / (len(s1) + len(s2))


