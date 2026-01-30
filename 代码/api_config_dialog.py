
"""
API配置对话框
提供用户友好的API配置界面
"""

import json
import os
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
                            QLabel, QLineEdit, QComboBox, QPushButton, 
                            QTextEdit, QGroupBox, QMessageBox, QTabWidget,
                            QWidget, QSpinBox, QDoubleSpinBox)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class APIConfigDialog(QDialog):
    """API配置对话框"""
    
    def __init__(self, config_path="ai_models_config.json", parent=None):
        super().__init__(parent)
        self.config_path = config_path
        self.config = self.load_config()
        
        self.init_ui()
        self.load_current_config()
        
    def get_models_by_provider(self, provider):
        """根据提供商获取模型列表"""
        models = []
        if self.config and "models" in self.config:
            # 定义提供商名称的变体映射
            provider_variants = {
                "aliyun": ["aliyun"],
                "volcano": ["volcano", "doubao", "volces"]  # 支持多种火山引擎提供商名称
            }
            
            # 获取当前提供商的所有可能名称
            target_providers = provider_variants.get(provider, [provider])
            
            for model_id, model_config in self.config["models"].items():
                model_provider = model_config.get("provider")
                if model_provider in target_providers:
                    models.append(model_id)
        return models if models else [f"请先配置{provider}模型"]
        
    def init_ui(self):
        """初始化用户界面"""
        self.setWindowTitle("🤖 AI API配置")
        self.setModal(True)
        self.resize(600, 500)
        
        layout = QVBoxLayout(self)
        
        # 创建选项卡
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)
        
        # 阿里云通义千问配置
        self.create_aliyun_tab()
        
        # 火山引擎豆包配置
        self.create_volcano_tab()
        
        # 通用配置
        self.create_common_tab()
        
        # 按钮区域
        buttons_layout = QHBoxLayout()
        
        self.test_btn = QPushButton("🔗 测试连接")
        self.test_btn.clicked.connect(self.test_connection)
        
        self.save_btn = QPushButton("💾 保存配置")
        self.save_btn.clicked.connect(self.save_config)
        
        self.cancel_btn = QPushButton("❌ 取消")
        self.cancel_btn.clicked.connect(self.reject)
        
        buttons_layout.addWidget(self.test_btn)
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.save_btn)
        buttons_layout.addWidget(self.cancel_btn)
        
        layout.addLayout(buttons_layout)
        
    def create_aliyun_tab(self):
        """创建阿里云配置选项卡"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 基本配置
        basic_group = QGroupBox("🔧 基本配置")
        basic_layout = QFormLayout(basic_group)
        
        self.aliyun_api_key = QLineEdit()
        self.aliyun_api_key.setPlaceholderText("请输入阿里云API密钥")
        self.aliyun_api_key.setEchoMode(QLineEdit.Password)
        basic_layout.addRow("API密钥*:", self.aliyun_api_key)
        
        self.aliyun_model = QComboBox()
        # 从配置文件动态获取阿里云模型
        aliyun_models = self.get_models_by_provider("aliyun")
        self.aliyun_model.addItems(aliyun_models)
        basic_layout.addRow("模型:", self.aliyun_model)
        
        layout.addWidget(basic_group)
        
        # 高级配置
        advanced_group = QGroupBox("⚙️ 高级配置")
        advanced_layout = QFormLayout(advanced_group)
        
        self.aliyun_temperature = QDoubleSpinBox()
        self.aliyun_temperature.setRange(0.0, 2.0)
        self.aliyun_temperature.setSingleStep(0.1)
        self.aliyun_temperature.setValue(0.0)
        advanced_layout.addRow("Temperature:", self.aliyun_temperature)
        
        self.aliyun_top_p = QDoubleSpinBox()
        self.aliyun_top_p.setRange(0.0, 1.0)
        self.aliyun_top_p.setSingleStep(0.1)
        self.aliyun_top_p.setValue(0.1)
        advanced_layout.addRow("Top P:", self.aliyun_top_p)
        
        self.aliyun_max_tokens = QSpinBox()
        self.aliyun_max_tokens.setRange(1, 100000)
        self.aliyun_max_tokens.setValue(81920)
        advanced_layout.addRow("最大输出Token:", self.aliyun_max_tokens)
        
        layout.addWidget(advanced_group)
        layout.addStretch()
        
        self.tab_widget.addTab(tab, "阿里云通义千问")
        
    def create_volcano_tab(self):
        """创建火山引擎配置选项卡"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 基本配置
        basic_group = QGroupBox("🔧 基本配置")
        basic_layout = QFormLayout(basic_group)
        
        self.volcano_api_key = QLineEdit()
        self.volcano_api_key.setPlaceholderText("请输入火山引擎API密钥")
        self.volcano_api_key.setEchoMode(QLineEdit.Password)
        basic_layout.addRow("API密钥*:", self.volcano_api_key)
        
        self.volcano_model = QComboBox()
        # 从配置文件动态获取火山引擎模型
        volcano_models = self.get_models_by_provider("volcano")
        self.volcano_model.addItems(volcano_models)
        basic_layout.addRow("模型:", self.volcano_model)
        
        layout.addWidget(basic_group)
        
        # 高级配置
        advanced_group = QGroupBox("⚙️ 高级配置")
        advanced_layout = QFormLayout(advanced_group)
        
        self.volcano_temperature = QDoubleSpinBox()
        self.volcano_temperature.setRange(0.0, 2.0)
        self.volcano_temperature.setSingleStep(0.1)
        self.volcano_temperature.setValue(0.0)
        advanced_layout.addRow("Temperature:", self.volcano_temperature)
        
        self.volcano_top_p = QDoubleSpinBox()
        self.volcano_top_p.setRange(0.0, 1.0)
        self.volcano_top_p.setSingleStep(0.1)
        self.volcano_top_p.setValue(0.9)
        advanced_layout.addRow("Top P:", self.volcano_top_p)
        
        self.volcano_max_tokens = QSpinBox()
        self.volcano_max_tokens.setRange(1, 10000)
        self.volcano_max_tokens.setValue(4000)
        advanced_layout.addRow("最大输出Token:", self.volcano_max_tokens)
        
        layout.addWidget(advanced_group)
        layout.addStretch()
        
        self.tab_widget.addTab(tab, "火山引擎豆包")
        
    def create_common_tab(self):
        """创建通用配置选项卡"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 通用配置
        common_group = QGroupBox("🔧 通用配置")
        common_layout = QFormLayout(common_group)
        
        self.default_model = QComboBox()
        # 从配置文件动态获取所有可用模型
        all_models = list(self.config.get("models", {}).keys()) if self.config else []
        if all_models:
            self.default_model.addItems(all_models)
        else:
            self.default_model.addItems(["请先配置模型"])
        common_layout.addRow("默认模型:", self.default_model)
        
        self.api_timeout = QSpinBox()
        self.api_timeout.setRange(30, 600)
        self.api_timeout.setValue(300)
        self.api_timeout.setSuffix(" 秒")
        common_layout.addRow("API超时时间:", self.api_timeout)
        
        self.retry_attempts = QSpinBox()
        self.retry_attempts.setRange(1, 10)
        self.retry_attempts.setValue(5)
        common_layout.addRow("重试次数:", self.retry_attempts)
        
        self.retry_delay = QSpinBox()
        self.retry_delay.setRange(1, 30)
        self.retry_delay.setValue(2)
        self.retry_delay.setSuffix(" 秒")
        common_layout.addRow("重试延迟:", self.retry_delay)
        
        layout.addWidget(common_group)
        layout.addStretch()
        
        self.tab_widget.addTab(tab, "通用设置")
        
    def load_config(self):
        """加载现有配置"""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        # 返回默认配置
        return {
            "models": {
                "qwen-flash-2025-07-28": {
                    "provider": "aliyun",
                    "api_key": "",
                    "base_url": "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                    "model_name": "qwen-flash-2025-07-28",
                    "max_input_tokens": 997952,
                    "max_output_tokens": 81920,
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "description": "阿里云通义千问Plus"
                },
                "doubao-seed-1-6-flash": {
                    "provider": "volcano",
                    "api_key": "",
                    "base_url": "https://ark.cn-beijing.volces.com/api/v3",
                    "model_name": "doubao-seed-1-6-flash-250828",
                    "max_input_tokens": 32000,
                    "max_output_tokens": 4000,
                    "temperature": 0.0,
                    "top_p": 0.9,
                    "description": "火山引擎豆包Flash模型"
                }
            },
            "default_model": "qwen-flash-2025-07-28",
            "common_config": {
                "api_timeout": 300,
                "retry_attempts": 5,
                "retry_delay": 2
            }
        }
        
    def load_current_config(self):
        """加载当前配置到界面"""
        models = self.config.get("models", {})
        common = self.config.get("common_config", {})
        
        # 动态加载阿里云配置（第一个阿里云模型）
        aliyun_models = self.get_models_by_provider("aliyun")
        if aliyun_models and aliyun_models[0] != "请先配置aliyun模型":
            aliyun_model_id = aliyun_models[0]
            aliyun_model = models.get(aliyun_model_id, {})
            self.aliyun_api_key.setText(aliyun_model.get("api_key", ""))
            if aliyun_model.get("model_name"):
                index = self.aliyun_model.findText(aliyun_model_id)
                if index >= 0:
                    self.aliyun_model.setCurrentIndex(index)
            self.aliyun_temperature.setValue(aliyun_model.get("temperature", 0.0))
            self.aliyun_top_p.setValue(aliyun_model.get("top_p", 0.1))
            self.aliyun_max_tokens.setValue(aliyun_model.get("max_output_tokens", 81920))
        
        # 动态加载火山引擎配置（第一个火山引擎模型）
        volcano_models = self.get_models_by_provider("volcano")
        if volcano_models and volcano_models[0] != "请先配置volcano模型":
            volcano_model_id = volcano_models[0]
            volcano_model = models.get(volcano_model_id, {})
            self.volcano_api_key.setText(volcano_model.get("api_key", ""))
            if volcano_model.get("model_name"):
                index = self.volcano_model.findText(volcano_model_id)
                if index >= 0:
                    self.volcano_model.setCurrentIndex(index)
            self.volcano_temperature.setValue(volcano_model.get("temperature", 0.0))
            self.volcano_top_p.setValue(volcano_model.get("top_p", 0.9))
            self.volcano_max_tokens.setValue(volcano_model.get("max_output_tokens", 4000))
        
        # 通用配置
        default_model = self.config.get("default_model", "")
        if default_model:
            index = self.default_model.findText(default_model)
            if index >= 0:
                self.default_model.setCurrentIndex(index)
            self.default_model.setCurrentIndex(index)
            
        self.api_timeout.setValue(common.get("api_timeout", 300))
        self.retry_attempts.setValue(common.get("retry_attempts", 5))
        self.retry_delay.setValue(common.get("retry_delay", 2))
        
    def save_config(self):
        """保存配置"""
        try:
            # 动态更新阿里云模型配置
            aliyun_models = self.get_models_by_provider("aliyun")
            if aliyun_models and aliyun_models[0] != "请先配置aliyun模型":
                aliyun_model_id = aliyun_models[0]
                if aliyun_model_id in self.config["models"]:
                    self.config["models"][aliyun_model_id].update({
                        "api_key": self.aliyun_api_key.text(),
                        "model_name": self.aliyun_model.currentText(),
                        "temperature": self.aliyun_temperature.value(),
                        "top_p": self.aliyun_top_p.value(),
                        "max_output_tokens": self.aliyun_max_tokens.value()
                    })
            
            # 动态更新火山引擎模型配置
            volcano_models = self.get_models_by_provider("volcano")
            if volcano_models and volcano_models[0] != "请先配置volcano模型":
                volcano_model_id = volcano_models[0]
                if volcano_model_id in self.config["models"]:
                    self.config["models"][volcano_model_id].update({
                        "api_key": self.volcano_api_key.text(),
                        "model_name": self.volcano_model.currentText(),
                        "temperature": self.volcano_temperature.value(),
                        "top_p": self.volcano_top_p.value(),
                        "max_output_tokens": self.volcano_max_tokens.value()
                    })
            
            self.config["default_model"] = self.default_model.currentText()
            self.config["common_config"].update({
                "api_timeout": self.api_timeout.value(),
                "retry_attempts": self.retry_attempts.value(),
                "retry_delay": self.retry_delay.value()
            })
            
            # 保存到文件
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
                
            QMessageBox.information(self, "保存成功", "✅ 配置已保存成功！")
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"❌ 保存配置失败:\n{str(e)}")
            
    def test_connection(self):
        """测试连接"""
        try:
            # 保存当前配置到临时配置用于测试
            temp_config = self.config.copy()
            
            # 测试当前选中的选项卡对应的模型
            current_tab = self.tab_widget.currentIndex()
            if current_tab == 0:  # 阿里云
                aliyun_models = self.get_models_by_provider("aliyun")
                if aliyun_models and aliyun_models[0] != "请先配置aliyun模型":
                    test_model = aliyun_models[0]
                    api_key = self.aliyun_api_key.text()
                    temp_config["models"][test_model]["api_key"] = api_key
                else:
                    QMessageBox.warning(self, "测试连接", "未找到阿里云模型配置")
                    return
            elif current_tab == 1:  # 火山引擎
                volcano_models = self.get_models_by_provider("volcano")
                if volcano_models and volcano_models[0] != "请先配置volcano模型":
                    test_model = volcano_models[0]
                    api_key = self.volcano_api_key.text()
                    temp_config["models"][test_model]["api_key"] = api_key
                else:
                    QMessageBox.warning(self, "测试连接", "未找到火山引擎模型配置")
                    return
            else:
                QMessageBox.information(self, "测试连接", "请在模型配置选项卡中测试连接")
                return
                
            if not api_key:
                QMessageBox.warning(self, "测试连接", "请先输入API密钥")
                return
                
            # 这里可以添加实际的连接测试逻辑
            QMessageBox.information(self, "测试连接", f"✅ {test_model} 连接测试成功！\n(此为演示，实际测试需要调用API)")
            
        except Exception as e:
            QMessageBox.critical(self, "测试失败", f"❌ 连接测试失败:\n{str(e)}")


if __name__ == '__main__':
    import sys
    from PyQt5.QtWidgets import QApplication
    
    app = QApplication(sys.argv)
    dialog = APIConfigDialog()
    dialog.show()
    sys.exit(app.exec_())
