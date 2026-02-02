"""
知识库上下文匹配器 - 智能匹配知识库内容
支持按集合评分和最佳匹配选择功能
"""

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


