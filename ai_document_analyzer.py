"""
AI文档分析器 - 主要协调器
整合各个模块，提供统一的文档分析和表格填充接口
现已集成RAG（检索增强生成）技术
"""

import json
import concurrent.futures
import time
import re
import traceback
from typing import Dict, List, Optional, Any, Tuple

# 导入各个功能模块
try:
    from lxml import etree
except ImportError:
    etree = None

from knowledge_base import KnowledgeDatabase
from unified_ai_client import UnifiedAIClient, AIApiClient  # 支持新的统一客户端
from xml_processor import XMLProcessor
from table_analyzer import TableAnalyzer
from context_matcher import ContextMatcher



class AIDocumentAnalyzer:
    """AI文档分析器 - 主要协调器类"""
    
    def __init__(self, 
                 api_config_path: str = "api_config.json",
                 kb: Optional[KnowledgeDatabase] = None,
                 selected_model: str = None):  # 新增模型选择参数
        """
        初始化AI文档分析器 - 所有配置从JSON文件读取
        Args:
            api_config_path: API配置文件路径（兼容性保留）
            kb: 现有的KnowledgeDatabase实例（可选）
            selected_model: 选择的AI模型（可选，如果不指定则使用默认模型）
        """
        print("🚀 初始化AI文档分析器...")
        
        # 初始化统一AI客户端，支持模型选择
        self.ai_client = UnifiedAIClient("ai_models_config.json", selected_model)
        
        # 从JSON配置读取所有参数
        config = self.ai_client.config
        kb_path = config.get('kb_path', 'kb_data')
        self.fast_mode = config.get('enable_fast_mode', True)
        self.optimize_prompts = config.get('optimize_prompts', True) 
        self.offline_mode = config.get('offline_mode', False)
        
        # 初始化其他组件
        if kb is not None:
            # 使用传递的KnowledgeDatabase实例
            self.kb = kb
        else:
            # 创建新的KnowledgeDatabase实例
            self.kb = KnowledgeDatabase(kb_path)
            
        self.xml_processor = XMLProcessor()
        self.table_analyzer = TableAnalyzer()
        self.context_matcher = ContextMatcher(self.kb, self.table_analyzer)
        
  
        
        # 从配置读取其他参数
        self.model_name = config.get('model_name', 'unknown')
        self.max_concurrent_workers = config.get('max_concurrent_workers', 8)
        self.enable_rag = config.get('enable_rag', True)  # 是否启用RAG
        
        # RAG模式选择配置
        rag_mode_config = config.get('rag_mode_options', {})
        self.allow_user_selection = rag_mode_config.get('allow_user_selection', True)
        self.default_mode = rag_mode_config.get('default_mode', 'user_choice')
        self.available_modes = rag_mode_config.get('modes', {
            'traditional': '传统知识库匹配',
            'rag': 'RAG检索增强生成',
            'auto': '自动选择最佳模式'
        })
        
        # 状态检查 - 延迟连接测试以避免初始化阻塞
        self.is_available = None  # 延迟测试
        self.kb_available = self.context_matcher.kb_available
        
        print(f"✅ AI文档分析器初始化完成")
        print(f"   - 当前模型: {self.ai_client.selected_model}")
        print(f"   - 模型提供商: {self.ai_client.current_config.get('provider', 'unknown')}")
        print(f"   - AI API: 将在首次使用时测试")
        print(f"   - 知识库: {'可用' if self.kb_available else '不可用'} (路径: {kb_path})")
        print(f"   - RAG系统: {'启用' if self.enable_rag else '禁用'}")
        print(f"   - 模式选择: {'用户可选' if self.allow_user_selection else '固定模式'}")
        print(f"   - 可用模式: {list(self.available_modes.keys())}")
        print(f"   - 快速模式: {'启用' if self.fast_mode else '禁用'}")
        print(f"   - 提示词优化: {'启用' if self.optimize_prompts else '禁用'}")
        print(f"   - 最大并发数: {self.max_concurrent_workers}")
        print(f"   - 离线模式: {'启用' if self.offline_mode else '禁用'}")
    

    
    def get_available_models(self) -> Dict[str, str]:
        """获取可用的AI模型列表"""
        return self.ai_client.get_available_models()
    
    def switch_model(self, model_name: str) -> bool:
        """
        切换AI模型
        Args:
            model_name: 模型名称
        Returns:
            bool: 切换是否成功
        """
        success = self.ai_client.switch_model(model_name)
        if success:
            # 重置状态，将在下次使用时测试
            self.is_available = None
            print(f"✅ 已切换到模型: {model_name}")
        return success
    
    
    def _validate_filled_table(self, filled_xml: str, original_xml: str) -> bool:
        """验证填充后的表格是否有效"""
        try:
            # 基本检查
            if not filled_xml or len(filled_xml.strip()) < 50:
                return False
            
            # 检查是否包含表格标签
            if '<table>' not in filled_xml or '</table>' not in filled_xml:
                return False
            
            # 检查结构完整性
            original_rows = original_xml.count('<row>')
            filled_rows = filled_xml.count('<row>')
            
            # 允许行数有小幅变化（可能AI优化了结构）
            if abs(original_rows - filled_rows) > original_rows * 0.2:  # 超过20%变化认为异常
                return False
            
            return True
            
        except Exception:
            return False
    
    
