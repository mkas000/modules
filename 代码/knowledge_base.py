"""
知识库管理系统 - 多维知识库管理
支持多集合数据存储、搜索和管理功能
"""

import json
import os
import re
from typing import Dict, List, Optional, Any


class KnowledgeDatabase:
    """多维知识库管理系统"""
    
    def __init__(self, db_path: str = "kb_data"):
        """
        初始化知识库
        Args:
            db_path: 知识库数据目录路径
        """
        self.db_path = db_path
        self.meta_file = os.path.join(db_path, "meta.json")
        self.collections_dir = os.path.join(db_path, "collections")
        self.blobs_dir = os.path.join(db_path, "blobs")
        
        # 确保目录存在
        os.makedirs(self.collections_dir, exist_ok=True)
        os.makedirs(self.blobs_dir, exist_ok=True)
        
        # 加载元数据
        self._load_meta()
    
    def _load_meta(self):
        """加载知识库元数据"""
        if os.path.exists(self.meta_file):
            try:
                with open(self.meta_file, 'r', encoding='utf-8') as f:
                    self.meta = json.load(f)
            except:
                self.meta = {"collections": {}, "version": "1.0"}
        else:
            self.meta = {"collections": {}, "version": "1.0"}
    
    def _save_meta(self):
        """保存知识库元数据"""
        with open(self.meta_file, 'w', encoding='utf-8') as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=2)
    
    def create_collection(self, collection_name: str, schema: Dict[str, str], description: Optional[str] = None) -> bool:
        """
        创建新的数据集合
        Args:
            collection_name: 集合名称
            schema: 字段模式定义，如 {"name": "string", "age": "number"}
            description: 集合描述（可选）
        Returns:
            bool: 创建是否成功
        """
        try:
            collection_path = os.path.join(self.collections_dir, collection_name)
            os.makedirs(collection_path, exist_ok=True)
            
            # 保存schema文件 - 使用统一的格式
            schema_file = os.path.join(collection_path, "schema.json")
            
            # 处理不同格式的schema输入
            if isinstance(schema, dict):
                # 如果schema是字典格式 {field: type}
                field_names = list(schema.keys())
            elif isinstance(schema, list):
                # 如果schema是列表格式 [field1, field2, ...]
                field_names = schema
                # 将列表转换为字典格式用于内部存储
                schema = {field: 'string' for field in schema}
            else:
                raise ValueError(f"Schema必须是字典或列表格式，收到: {type(schema)}")
            
            schema_data = {
                "name": collection_name,
                "fields": field_names,
                "description": description or ""
            }
            with open(schema_file, 'w', encoding='utf-8') as f:
                json.dump(schema_data, f, ensure_ascii=False, indent=2)
            
            # 创建空的记录文件
            records_file = os.path.join(collection_path, "records.jsonl")
            if not os.path.exists(records_file):
                with open(records_file, 'w', encoding='utf-8') as f:
                    pass
            
            # 更新元数据
            collection_meta = {
                "schema": schema,
                "created_at": json.dumps({"timestamp": "now"}),
                "record_count": 0
            }
            
            # 如果提供了描述，添加到元数据中
            if description:
                collection_meta["description"] = description
                
            self.meta["collections"][collection_name] = collection_meta
            self._save_meta()
            
            print(f"✅ 成功创建集合: {collection_name}")
            return True
            
        except Exception as e:
            print(f"❌ 创建集合失败: {e}")
            return False
    
    def get_collection_description(self, collection_name: str) -> Optional[str]:
        """
        获取集合描述信息
        Args:
            collection_name: 集合名称
        Returns:
            Optional[str]: 集合描述，如果不存在则返回None
        """
        if collection_name in self.meta["collections"]:
            return self.meta["collections"][collection_name].get("description")
        return None
    
    def add_record(self, collection_name: str, record: Dict[str, Any]) -> bool:
        """
        向集合添加记录
        Args:
            collection_name: 集合名称
            record: 记录数据
        Returns:
            bool: 添加是否成功
        """
        try:
            if collection_name not in self.meta["collections"]:
                print(f"❌ 集合不存在: {collection_name}")
                return False
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            
            with open(records_file, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=False) + '\n')
            
            # 更新记录数
            self.meta["collections"][collection_name]["record_count"] += 1
            self._save_meta()
            
            return True
            
        except Exception as e:
            print(f"❌ 添加记录失败: {e}")
            return False
    
    def search_records(self, collection_name: str, query: str = "", limit: int = 10) -> List[Dict[str, Any]]:
        """
        搜索集合中的记录 - 支持模糊匹配
        Args:
            collection_name: 集合名称
            query: 搜索查询词
            limit: 返回记录数限制
        Returns:
            List[Dict]: 匹配的记录列表
        """
        try:
            if collection_name not in self.meta["collections"]:
                return []
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            if not os.path.exists(records_file):
                return []
            
            results = []
            query_lower = query.lower() if query else ""
            
            with open(records_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        record = json.loads(line)
                        
                        # 如果没有查询词，返回所有记录
                        if not query:
                            results.append(record)
                            if len(results) >= limit:
                                break
                            continue
                        
                        # 增强的模糊匹配
                        match_score = self._calculate_fuzzy_match_score(record, query_lower)
                        
                        if match_score > 0:
                            # 将匹配分数作为记录的属性存储，用于后续排序
                            record_with_score = record.copy()
                            record_with_score['_match_score'] = match_score
                            results.append(record_with_score)
                    
                    except json.JSONDecodeError:
                        continue
            
            # 按匹配分数排序
            results.sort(key=lambda x: x.get('_match_score', 0), reverse=True)
            
            # 移除分数属性并返回限制数量的结果
            final_results = []
            for record in results[:limit]:
                if '_match_score' in record:
                    del record['_match_score']
                final_results.append(record)
            
            return final_results
            
        except Exception as e:
            print(f"❌ 搜索记录失败: {e}")
            return []
    
    def _calculate_fuzzy_match_score(self, record: Dict[str, Any], query: str) -> float:
        """
        计算记录与查询的模糊匹配分数
        Args:
            record: 记录数据
            query: 查询词（小写）
        Returns:
            float: 匹配分数（0-1，越高越匹配）
        """
        max_score = 0.0
        
        # 提取查询中的数字（用于年份等数字匹配）
        query_numbers = self._extract_numbers(query)
        
        for key, value in record.items():
            if not value:
                continue
                
            key_lower = key.lower()
            value_str = str(value).lower()
            
            # 1. 完全匹配（最高分）
            if query == key_lower or query == value_str:
                max_score = max(max_score, 1.0)
                continue
            
            # 2. 直接包含匹配
            if query in key_lower:
                max_score = max(max_score, 0.8)
            elif query in value_str:
                # 根据匹配长度调整分数
                match_ratio = len(query) / len(value_str)
                if match_ratio > 0.5:  # 查询词占值的一半以上
                    max_score = max(max_score, 0.7)
                else:
                    max_score = max(max_score, 0.5)
            
            # 3. 数字模糊匹配（如"2024年"匹配"2024"）
            if query_numbers:
                value_numbers = self._extract_numbers(value_str)
                for q_num in query_numbers:
                    if q_num in value_numbers:
                        # 数字匹配分数
                        max_score = max(max_score, 0.6)
                        break
            
            # 4. 部分词匹配
            query_words = self._split_words(query)
            value_words = self._split_words(value_str) + self._split_words(key_lower)
            
            if query_words and value_words:
                word_matches = 0
                for q_word in query_words:
                    for v_word in value_words:
                        if q_word in v_word or v_word in q_word:
                            word_matches += 1
                            break
                
                if word_matches > 0:
                    word_match_ratio = word_matches / len(query_words)
                    max_score = max(max_score, 0.3 + 0.3 * word_match_ratio)
            
            # 5. 字符相似度匹配（编辑距离）
            for text in [key_lower, value_str]:
                if len(text) > 2 and len(query) > 2:  # 避免短文本误匹配
                    similarity = self._calculate_similarity(query, text)
                    if similarity > 0.7:  # 相似度阈值
                        max_score = max(max_score, 0.4 * similarity)
        
        return max_score
    
    def _extract_numbers(self, text: str) -> List[str]:
        """
        从文本中提取数字
        Args:
            text: 输入文本
        Returns:
            List[str]: 数字列表
        """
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
        # 使用正则表达式分割中英文词汇
        words = re.findall(r'[\u4e00-\u9fff]+|[a-zA-Z]+|\d+', text)
        return [w for w in words if len(w) > 1]  # 过滤单字符
    
    def _calculate_similarity(self, s1: str, s2: str) -> float:
        """
        计算两个字符串的相似度（简化版编辑距离）
        Args:
            s1: 字符串1
            s2: 字符串2
        Returns:
            float: 相似度（0-1）
        """
        if not s1 or not s2:
            return 0.0
        
        # 计算最长公共子序列长度
        m, n = len(s1), len(s2)
        if m > n:
            s1, s2 = s2, s1
            m, n = n, m
        
        # 简化算法：计算公共字符比例
        common_chars = 0
        s2_chars = list(s2)
        
        for char in s1:
            if char in s2_chars:
                s2_chars.remove(char)
                common_chars += 1
        
        return (2.0 * common_chars) / (len(s1) + len(s2))
    
    def get_all_collections(self) -> Dict[str, Dict]:
        """获取所有集合信息"""
        return self.meta.get("collections", {})
    
    def get_collection_schema(self, collection_name: str) -> Optional[Dict[str, str]]:
        """获取集合的schema"""
        try:
            if collection_name not in self.meta["collections"]:
                return None
            
            schema_file = os.path.join(self.collections_dir, collection_name, "schema.json")
            if os.path.exists(schema_file):
                with open(schema_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            
            return self.meta["collections"][collection_name].get("schema", {})
            
        except Exception as e:
            print(f"❌ 获取schema失败: {e}")
            return None
    
    def delete_collection(self, collection_name: str) -> bool:
        """删除集合"""
        try:
            if collection_name not in self.meta["collections"]:
                print(f"❌ 集合不存在: {collection_name}")
                return False
            
            # 删除集合目录
            collection_path = os.path.join(self.collections_dir, collection_name)
            import shutil
            if os.path.exists(collection_path):
                shutil.rmtree(collection_path)
            
            # 从元数据中删除
            del self.meta["collections"][collection_name]
            self._save_meta()
            
            print(f"✅ 成功删除集合: {collection_name}")
            return True
            
        except Exception as e:
            print(f"❌ 删除集合失败: {e}")
            return False
    
    def delete_record_by_index(self, collection_name: str, index: int) -> bool:
        """
        按索引删除记录
        Args:
            collection_name: 集合名称
            index: 记录索引（从0开始）
        Returns:
            bool: 删除是否成功
        """
        try:
            if collection_name not in self.meta["collections"]:
                print(f"❌ 集合不存在: {collection_name}")
                return False
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            if not os.path.exists(records_file):
                print(f"❌ 记录文件不存在: {records_file}")
                return False
            
            # 读取所有记录
            records = []
            with open(records_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            record = json.loads(line)
                            records.append(record)
                        except json.JSONDecodeError as e:
                            print(f"⚠️  跳过无效记录: {line[:50]}... - {e}")
                            continue
            
            # 检查索引有效性
            if index < 0 or index >= len(records):
                print(f"❌ 索引超出范围: {index}，记录总数: {len(records)}")
                return False
            
            # 删除指定索引的记录
            deleted_record = records.pop(index)
            print(f"🗑️ 删除记录[{index}]: {json.dumps(deleted_record, ensure_ascii=False)[:100]}...")
            
            # 重写文件
            with open(records_file, 'w', encoding='utf-8') as f:
                for record in records:
                    f.write(json.dumps(record, ensure_ascii=False) + '\n')
            
            # 更新元数据中的记录数
            if "record_count" in self.meta["collections"][collection_name]:
                self.meta["collections"][collection_name]["record_count"] = len(records)
                self._save_meta()
            
            print(f"✅ 成功删除记录，剩余记录数: {len(records)}")
            return True
            
        except Exception as e:
            print(f"❌ 删除记录失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def update_record_by_index(self, collection_name: str, index: int, new_data: Dict[str, Any]) -> bool:
        """
        按索引更新记录
        Args:
            collection_name: 集合名称
            index: 记录索引（从0开始）
            new_data: 新的记录数据
        Returns:
            bool: 更新是否成功
        """
        try:
            if collection_name not in self.meta["collections"]:
                print(f"❌ 集合不存在: {collection_name}")
                return False
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            if not os.path.exists(records_file):
                print(f"❌ 记录文件不存在: {records_file}")
                return False
            
            # 读取所有记录
            records = []
            with open(records_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            record = json.loads(line)
                            records.append(record)
                        except json.JSONDecodeError as e:
                            print(f"⚠️  跳过无效记录: {line[:50]}... - {e}")
                            continue
            
            # 检查索引有效性
            if index < 0 or index >= len(records):
                print(f"❌ 索引超出范围: {index}，记录总数: {len(records)}")
                return False
            
            # 保存原记录用于日志记录
            old_record = records[index].copy()
            
            # 更新记录
            records[index] = new_data
            print(f"🔄 更新记录[{index}]:")
            print(f"   原数据: {json.dumps(old_record, ensure_ascii=False)[:100]}...")
            print(f"   新数据: {json.dumps(new_data, ensure_ascii=False)[:100]}...")
            
            # 重写文件
            with open(records_file, 'w', encoding='utf-8') as f:
                for record in records:
                    f.write(json.dumps(record, ensure_ascii=False) + '\n')
            
            print(f"✅ 成功更新记录")
            return True
            
        except Exception as e:
            print(f"❌ 更新记录失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_all_records(self, collection_name: str) -> List[Dict[str, Any]]:
        """
        获取集合中的所有记录
        Args:
            collection_name: 集合名称
        Returns:
            List[Dict[str, Any]]: 记录列表
        """
        try:
            if collection_name not in self.meta["collections"]:
                print(f"❌ 集合不存在: {collection_name}")
                return []
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            if not os.path.exists(records_file):
                return []
            
            records = []
            with open(records_file, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f):
                    line = line.strip()
                    if line:
                        try:
                            record = json.loads(line)
                            records.append(record)
                        except json.JSONDecodeError as e:
                            print(f"⚠️  跳过第{line_num+1}行无效记录: {line[:50]}... - {e}")
                            continue
            
            return records
            
        except Exception as e:
            print(f"❌ 获取记录失败: {e}")
            return []

    def get_collection_stats(self, collection_name: str) -> Dict[str, Any]:
        """获取集合统计信息"""
        try:
            if collection_name not in self.meta["collections"]:
                return {"error": "集合不存在"}
            
            records_file = os.path.join(self.collections_dir, collection_name, "records.jsonl")
            if not os.path.exists(records_file):
                return {"record_count": 0, "file_size": 0}
            
            # 统计记录数
            record_count = 0
            with open(records_file, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        record_count += 1
            
            # 文件大小
            file_size = os.path.getsize(records_file)
            
            return {
                "record_count": record_count,
                "file_size": file_size,
                "schema": self.get_collection_schema(collection_name)
            }
            
        except Exception as e:
            return {"error": str(e)}
