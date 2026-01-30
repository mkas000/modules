"""
统一AI客户端 - 基于LangChain框架，支持多个AI模型提供商
支持阿里云通义千问和火山引擎豆包模型
"""

import json
import os
import time
from typing import Dict, List, Optional, Any

# LangChain imports
from langchain_core.language_models.llms import LLM
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

# 为了保持向后兼容，保留requests作为备用方案
import requests


class UnifiedAIClient:
    """统一AI客户端，基于LangChain框架，支持多个模型提供商"""
    
    def __init__(self, config_path: str = "ai_models_config.json", selected_model: str = None):
        """
        初始化统一AI客户端
        Args:
            config_path: AI模型配置文件路径
            selected_model: 选择的模型名称，如果为None则使用默认模型
        """
        self.config_path = config_path
        self.models_config = self._load_models_config()
        self.selected_model = selected_model or self.models_config.get('default_model', 'qwen-plus')
        self.current_config = self._get_current_model_config()
        
        # LangChain相关属性
        self.langchain_llm = None
        self.langchain_initialized = False
        
        # 延迟连接测试，避免初始化时阻塞
        self.is_available = None  # 将在首次调用时测试
        
        # 初始化LangChain LLM
        self._init_langchain_llm()
    
    def _load_models_config(self) -> Dict:
        """加载AI模型配置"""
        try:
            if os.path.exists(self.config_path):
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                print(f"✅ 成功加载AI模型配置: {self.config_path}")
                return config
            else:
                print("💡 未找到ai_models_config.json，创建默认配置")
                default_config = self._get_default_models_config()
                self._save_config(default_config)
                return default_config
        except Exception as e:
            print(f"❌ 加载AI模型配置失败: {e}")
            return self._get_default_models_config()
    
    def _get_default_models_config(self) -> Dict:
        """获取默认AI模型配置，与ai_models_config.json保持一致"""
        return {
            "models": {
                "qwen-plus": {
                    "provider": "aliyun",
                    "api_key": "sk-c1a6350a8c8d45baac44b2cc018a88e5",
                    "base_url": "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                    "model_name": "qwen-plus",
                    "max_input_tokens": 997952,
                    "max_output_tokens": 81920,
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "description": "阿里云通义千问Plus智能模型"
                },
                "qwen-flash-2025-07-28": {
                    "provider": "aliyun",
                    "api_key": "sk-c1a6350a8c8d45baac44b2cc018a88e5",
                    "base_url": "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                    "model_name": "qwen-flash-2025-07-28",
                    "max_input_tokens": 997952,
                    "max_output_tokens": 81920,
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "description": "阿里云通义千问Flash最新版本"
                },
                "doubao-seed-1-6-flash": {
                    "provider": "volcano",
                    "api_key": "4f5f5993-899a-4dd3-a682-d201e932cfef",
                    "base_url": "https://ark.cn-beijing.volces.com/api/v3",
                    "model_name": "doubao-seed-1-6-flash-250828",
                    "max_input_tokens": 32000,
                    "max_output_tokens": 9999,
                    "temperature": 0.0,
                    "top_p": 0.9,
                    "description": "火山引擎豆包Flash模型"
                }
            },
            "default_model": "qwen-plus",
            "common_config": {
                "api_timeout": 300,
                "retry_attempts": 5,
                "retry_delay": 2,
                "enable_thinking_mode": False,
                "enable_stream": False,
                "enable_reasoning": False
            }
        }
    
    def _init_langchain_llm(self):
        """初始化LangChain LLM实例"""
        try:
            provider = self.current_config.get("provider", "")
            
            if provider == "volcano":
                # 火山引擎豆包模型 - 使用OpenAI兼容接口
                self.langchain_llm = ChatOpenAI(
                    model_name=self.current_config.get("model_name", "doubao-seed-1-6-flash-250828"),
                    openai_api_key=self.current_config.get("api_key"),
                    openai_api_base=self.current_config.get("base_url"),
                    temperature=self.current_config.get("temperature", 0.1),
                    max_tokens=self.current_config.get("max_output_tokens", 4096),
                    top_p=self.current_config.get("top_p", 0.9),
                    request_timeout=self.current_config.get("api_timeout", 300)
                )
                print(f"✅ LangChain LLM初始化成功: {self.selected_model} (火山引擎)")
                
            elif provider == "aliyun":
                # 阿里云通义千问模型 - 使用自定义LLM
                self.langchain_llm = self._create_aliyun_llm()
                print(f"✅ LangChain LLM初始化成功: {self.selected_model} (阿里云)")
                
            else:
                print(f"⚠️ 未知提供商: {provider}，使用默认配置")
                self.langchain_llm = ChatOpenAI(
                    model_name=self.current_config.get("model_name", "gpt-3.5-turbo"),
                    openai_api_key=self.current_config.get("api_key", "dummy-key"),
                    temperature=self.current_config.get("temperature", 0.1),
                    max_tokens=self.current_config.get("max_output_tokens", 4096)
                )
            
            self.langchain_initialized = True
            
        except Exception as e:
            print(f"❌ LangChain LLM初始化失败: {e}")
            self.langchain_initialized = False
            self.langchain_llm = None
    
    def _create_aliyun_llm(self):
        """为阿里云通义千问创建自定义LLM"""
        from langchain_core.language_models.llms import LLM
        from typing import Optional, List, Any
        from pydantic import Field
        
        class AliyunLLM(LLM):
            """阿里云通义千问自定义LLM"""
            
            api_key: str
            base_url: str
            model_name: str = "qwen-plus"
            temperature: float = 0.1
            max_tokens: int = 32768
            top_p: float = 0.1
            timeout: int = 300
            
            @property
            def _llm_type(self) -> str:
                return "aliyun_qwen"
            
            def _call(self, prompt: str, stop: Optional[List[str]] = None, **kwargs) -> str:
                """调用阿里云API"""
                try:
                    # 从kwargs中获取参数，如果没有则使用默认值
                    temperature = kwargs.get('temperature', self.temperature)
                    max_tokens = kwargs.get('max_tokens', self.max_tokens)
                    top_p = kwargs.get('top_p', self.top_p)
                    
                    # 将prompt转换为messages格式
                    messages = [{"role": "user", "content": prompt}]
                    
                    # 使用原有的阿里云API调用方法
                    payload = {
                        "model": self.model_name,
                        "input": {"messages": messages},
                        "parameters": {
                            "temperature": temperature,
                            "max_tokens": max_tokens,
                            "top_p": top_p,
                            "enable_search": False,
                            "incremental_output": False
                        }
                    }
                    
                    headers = {
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    }
                    
                    response = requests.post(
                        self.base_url,
                        headers=headers,
                        json=payload,
                        timeout=self.timeout
                    )
                    
                    if response.status_code == 200:
                        result = response.json()
                        ai_response = result.get("output", {}).get("text", "").strip()
                        return ai_response
                    else:
                        print(f"❌ 阿里云API请求失败: {response.status_code} - {response.text}")
                        return f"API请求失败: {response.status_code}"
                        
                except Exception as e:
                    print(f"❌ 阿里云API调用异常: {e}")
                    return f"API调用异常: {str(e)}"
        
        # 使用当前配置创建AliyunLLM实例
        return AliyunLLM(
            api_key=self.current_config.get("api_key"),
            base_url=self.current_config.get("base_url"),
            model_name=self.current_config.get("model_name", "qwen-plus"),
            temperature=self.current_config.get("temperature", 0.1),
            max_tokens=self.current_config.get("max_output_tokens", 32768),
            top_p=self.current_config.get("top_p", 0.1),
            timeout=self.current_config.get("api_timeout", 300)
        )
    
    def _get_current_model_config(self) -> Dict:
        """获取当前选择模型的配置"""
        model_config = self.models_config.get('models', {}).get(self.selected_model, {})
        common_config = self.models_config.get('common_config', {})
        
        # 合并模型配置和通用配置
        merged_config = {**common_config, **model_config}
        return merged_config
    
    def _save_config(self, config: Dict) -> bool:
        """保存配置到文件"""
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"❌ 保存配置失败: {e}")
            return False
    
    def get_available_models(self) -> Dict[str, str]:
        """获取可用模型列表"""
        models = {}
        for model_id, config in self.models_config.get('models', {}).items():
            models[model_id] = config.get('description', model_id)
        return models
    
    def switch_model(self, model_name: str) -> bool:
        """切换模型"""
        if model_name in self.models_config.get('models', {}):
            self.selected_model = model_name
            self.current_config = self._get_current_model_config()
            self.is_available = None  # 重置连接状态，将在下次调用时测试
            self.langchain_initialized = False  # 重置LangChain状态
            self.langchain_llm = None  # 清除现有LLM
            
            # 重新初始化LangChain LLM
            self._init_langchain_llm()
            
            print(f"✅ 已切换到模型: {model_name}")
            return True
        else:
            print(f"❌ 模型不存在: {model_name}")
            return False
    
    def set_current_model(self, model_name: str) -> bool:
        """设置当前模型（switch_model的别名）"""
        return self.switch_model(model_name)
    
    def ensure_connection(self) -> bool:
        """确保连接已测试，如果未测试则进行测试"""
        if self.is_available is None:
            print(f"🔧 正在测试 {self.selected_model} 连接...")
            # 使用LangChain直接进行连接测试
            if not self.langchain_initialized:
                print("⚠️ LangChain LLM未初始化")
                self.is_available = False
                return self.is_available
            
            try:
                # 发送简单测试请求
                test_messages = [
                    SystemMessage(content="你是一个测试助手。"),
                    HumanMessage(content="简单回复'测试成功'")
                ]
                
                response = self.langchain_llm.invoke(test_messages, max_tokens=10)
                response_text = response.content if hasattr(response, 'content') else str(response)
                
                if response_text and "测试" in response_text:
                    print(f"✅ {self.selected_model} API连接测试成功")
                    self.is_available = True
                else:
                    print(f"⚠️ {self.selected_model} API连接测试失败")
                    self.is_available = False
                    
            except Exception as e:
                print(f"⚠️ {self.selected_model} API连接测试异常: {e}")
                self.is_available = False
        return self.is_available
    
    def _test_connection(self) -> bool:
        """测试API连接，使用LangChain框架"""
        if not self.langchain_initialized:
            print("⚠️ LangChain LLM未初始化")
            return False
        
        try:
            # 发送简单测试请求
            test_messages = [
                SystemMessage(content="你是一个测试助手。"),
                HumanMessage(content="简单回复'测试成功'")
            ]
            
            response = self.langchain_llm.invoke(test_messages, max_tokens=10)
            response_text = response.content if hasattr(response, 'content') else str(response)
            
            if response_text and "测试" in response_text:
                print(f"✅ {self.selected_model} API连接测试成功")
                return True
            else:
                print(f"⚠️ {self.selected_model} API连接测试失败")
                return False
                
        except Exception as e:
            print(f"⚠️ {self.selected_model} API连接测试异常: {e}")
            return False
    
    def _make_request_aliyun(self, messages: List[Dict], max_tokens: int = None, temperature: float = None) -> Optional[str]:
        """阿里云API请求"""
        try:
            payload = {
                "model": self.current_config.get("model_name", "qwen-flash-2025-07-28"),
                "input": {"messages": messages},
                "parameters": {
                    "temperature": temperature or self.current_config.get("temperature", 0.1),
                    "max_tokens": max_tokens or self.current_config.get("max_output_tokens", 32768),
                    "top_p": self.current_config.get("top_p", 0.1),
                    "enable_search": self.models_config.get("common_config", {}).get("enable_reasoning", False),
                    "incremental_output": self.models_config.get("common_config", {}).get("enable_stream", False)
                }
            }
            
            headers = {
                "Authorization": f"Bearer {self.current_config['api_key']}",
                "Content-Type": "application/json"
            }
            
            response = requests.post(
                self.current_config.get("base_url"),
                headers=headers,
                json=payload,
                timeout=self.current_config.get("api_timeout", 300)
            )
            
            if response.status_code == 200:
                result = response.json()
                ai_response = result.get("output", {}).get("text", "").strip()
                return ai_response
            else:
                print(f"❌ 阿里云API请求失败: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ 阿里云API请求异常: {e}")
            return None
    
    def _make_request_doubao(self, messages: List[Dict], max_tokens: int = None, temperature: float = None) -> Optional[str]:
        """火山引擎豆包API请求 - 使用OpenAI兼容接口"""
        try:
            # 尝试使用OpenAI客户端（火山引擎支持OpenAI兼容接口）
            try:
                from openai import OpenAI
                
                # 创建OpenAI兼容客户端
                client = OpenAI(
                    base_url=self.current_config.get("base_url"),
                    api_key=self.current_config.get("api_key")
                )
                
                response = client.chat.completions.create(
                    model=self.current_config.get("model_name", "doubao-seed-1-6-flash-250828"),
                    messages=messages,
                    temperature=temperature or self.current_config.get("temperature", 0.1),
                    max_tokens=max_tokens or self.current_config.get("max_output_tokens", 4096),
                    top_p=self.current_config.get("top_p", 0.9),
                    stream=self.models_config.get("common_config", {}).get("enable_stream", False)  # 从配置读取流式输出设置
                )
                
                if response.choices:
                    return response.choices[0].message.content.strip()
                else:
                    print("❌ 豆包API响应为空")
                    return None
                    
            except ImportError:
                print("⚠️ OpenAI库未安装，回退到requests方式")
                # 回退到原来的requests方式，但修正端点
                return self._make_request_doubao_fallback(messages, max_tokens, temperature)
                
        except Exception as e:
            print(f"❌ 豆包API请求异常: {e}")
            return None
            
    def _make_request_doubao_fallback(self, messages: List[Dict], max_tokens: int = None, temperature: float = None) -> Optional[str]:
        """火山引擎豆包API请求 - requests回退方式"""
        try:
            # 确保使用正确的chat completions端点
            base_url = self.current_config.get("base_url", "https://ark.cn-beijing.volces.com/api/v3")
            if not base_url.endswith("/chat/completions"):
                if base_url.endswith("/"):
                    base_url = base_url + "chat/completions"
                else:
                    base_url = base_url + "/chat/completions"
            
            payload = {
                "model": self.current_config.get("model_name", "doubao-seed-1-6-flash-250828"),
                "messages": messages,
                "temperature": temperature or self.current_config.get("temperature", 0.1),
                "max_tokens": max_tokens or self.current_config.get("max_output_tokens", 4096),
                "top_p": self.current_config.get("top_p", 0.9),
                "stream": self.models_config.get("common_config", {}).get("enable_stream", False)  # 从配置读取流式输出设置
            }
            
            headers = {
                "Authorization": f"Bearer {self.current_config['api_key']}",
                "Content-Type": "application/json"
            }
            
            response = requests.post(
                base_url,
                headers=headers,
                json=payload,
                timeout=self.current_config.get("api_timeout", 300)
            )
            
            if response.status_code == 200:
                result = response.json()
                choices = result.get("choices", [])
                if choices:
                    ai_response = choices[0].get("message", {}).get("content", "").strip()
                    return ai_response
                else:
                    print("❌ 豆包API响应格式异常")
                    return None
            else:
                print(f"❌ 豆包API请求失败: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ 豆包API请求异常: {e}")
            return None
    
    def _make_request(self, messages: List[Dict], max_tokens: int = None, temperature: float = None) -> Optional[str]:
        """发送API请求，根据提供商类型选择对应的请求方法"""
        provider = self.current_config.get("provider", "aliyun")
        
        if provider == "aliyun":
            return self._make_request_aliyun(messages, max_tokens, temperature)
        elif provider in ["doubao", "volcano", "volces"]:  # 支持多种火山引擎提供商名称
            return self._make_request_doubao(messages, max_tokens, temperature)
        else:
            print(f"❌ 不支持的提供商: {provider}")
            return None
    
    def call_api(self, messages: List[Dict], max_tokens: int = None, max_retries: int = None) -> Optional[str]:
        """
        调用AI API，使用LangChain框架，支持重试机制
        Args:
            messages: 消息列表
            max_tokens: 最大token数
            max_retries: 最大重试次数
        Returns:
            Optional[str]: API响应内容
        """
        # 确保LangChain LLM已初始化
        if not self.langchain_initialized:
            print("❌ LangChain LLM未初始化")
            return None
        
        max_retries = max_retries or self.current_config.get("retry_attempts", 3)
        retry_delay = self.current_config.get("retry_delay", 2)
        
        # 将消息列表转换为LangChain格式
        langchain_messages = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            
            if role == "system":
                langchain_messages.append(SystemMessage(content=content))
            elif role == "user":
                langchain_messages.append(HumanMessage(content=content))
            # 注意：LangChain的ChatOpenAI不支持AssistantMessage，所以我们跳过assistant消息
        
        for attempt in range(max_retries):
            try:
                print(f"🔄 第 {attempt + 1} 次尝试调用 {self.selected_model} API...")
                
                # 根据重试次数调整参数
                current_max_tokens = max_tokens or self.current_config.get("max_output_tokens", 32768)
                current_temperature = self.current_config.get("temperature", 0.1)
                
                if attempt > 0:
                    # 重试时略微调整参数
                    current_temperature = min(0.3, current_temperature + 0.05 * attempt)
                    print(f"🎛️ 重试参数调整: temperature={current_temperature}")
                
                # 使用LangChain调用API
                response = self.langchain_llm.invoke(
                    langchain_messages,
                    temperature=current_temperature,
                    max_tokens=current_max_tokens
                )
                
                if response:
                    response_text = response.content if hasattr(response, 'content') else str(response)
                    print(f"✅ {self.selected_model} API调用成功 (长度: {len(response_text)} 字符)")
                    return response_text
                else:
                    if attempt < max_retries - 1:
                        print(f"⏳ 等待 {retry_delay} 秒后重试...")
                        time.sleep(retry_delay)
                        retry_delay *= 1.5  # 指数退避
                    else:
                        print("❌ 所有重试都失败")
                        return None
                        
            except Exception as e:
                print(f"❌ 第 {attempt + 1} 次API调用异常: {e}")
                if attempt < max_retries - 1:
                    print(f"⏳ 等待 {retry_delay} 秒后重试...")
                    time.sleep(retry_delay)
                    retry_delay *= 1.5
                else:
                    print("❌ 所有重试都失败")
                    return None
        
        return None
    
    def get_model_info(self) -> Dict:
        """获取当前模型信息"""
        # 确保连接状态已知
        is_available = self.is_available if self.is_available is not None else False
        
        return {
            "model": self.selected_model,
            "provider": self.current_config.get("provider", "unknown"),
            "model_name": self.current_config.get("model_name", self.selected_model),
            "max_input_tokens": self.current_config.get("max_input_tokens", 32768),
            "max_output_tokens": self.current_config.get("max_output_tokens", 32768),
            "temperature": self.current_config.get("temperature", 0.1),
            "is_available": is_available,
            "description": self.current_config.get("description", "无描述")
        }
    
    @property
    def config(self) -> Dict:
        """获取完整配置（为了兼容性）"""
        # 合并模型配置和通用配置，用于向后兼容
        full_config = {}
        full_config.update(self.models_config.get('common_config', {}))
        full_config.update(self.current_config)
        full_config['model_name'] = self.selected_model
        return full_config
    
    def update_model_config(self, model_name: str, **kwargs) -> bool:
        """
        更新特定模型的配置
        Args:
            model_name: 模型名称
            **kwargs: 配置参数
        Returns:
            bool: 更新是否成功
        """
        try:
            if model_name not in self.models_config.get('models', {}):
                print(f"❌ 模型不存在: {model_name}")
                return False
            
            # 更新模型配置
            for key, value in kwargs.items():
                self.models_config['models'][model_name][key] = value
            
            # 保存配置到文件
            self._save_config(self.models_config)
            
            # 如果是当前模型，重新加载配置
            if model_name == self.selected_model:
                self.current_config = self._get_current_model_config()
                self.is_available = self._test_connection()
            
            print(f"✅ 模型 {model_name} 配置更新成功")
            return True
            
        except Exception as e:
            print(f"❌ 更新模型配置失败: {e}")
            return False


# 兼容性接口
class AIApiClient(UnifiedAIClient):
    """为了向后兼容的AIApiClient类"""
    
    def __init__(self, config_path: str = "api_config.json"):
        # 尝试读取旧配置并转换为新格式
        old_config = self._load_old_config(config_path)
        if old_config:
            # 将旧配置转换为新的模型配置格式
            self._convert_old_config_to_new(old_config)
        
        super().__init__("ai_models_config.json")
    
    def _load_old_config(self, config_path: str) -> Optional[Dict]:
        """加载旧的API配置"""
        try:
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception:
            pass
        return None
    
    def _convert_old_config_to_new(self, old_config: Dict):
        """将旧配置转换为新的模型配置格式"""
        # 这里可以根据需要将旧配置迁移到新的模型配置中
        pass


def get_ai_client(config_path: str = "api_config.json") -> UnifiedAIClient:
    """获取AI客户端实例（兼容接口）"""
    return AIApiClient(config_path)
