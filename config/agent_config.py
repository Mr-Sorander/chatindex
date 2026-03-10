# Agent配置文件
import os
from dotenv import load_dotenv
from pydantic import SecretStr
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv(verbose=True) # 加载.env文件配置
api_key = os.getenv("API_KEY")
coding_plan_key = os.getenv("CODING_PLAN_KEY")
coding_plan_base_url = os.getenv("CODING_PLAN_BASE_URL")

# 大模型配置
MODEL_CONFIG = {
    "qwen_flash": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": api_key,
        "model": "qwen_flash",
        "temperature": 0.1
    },
    "qwen_plus_latest": {
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key": api_key,
            "model": "qwen-plus-latest",
            "temperature": 0.1
        },
    "qwen3.5-plus": {
        "base_url": coding_plan_base_url,
        "api_key": coding_plan_key,
        "model": "qwen3.5-plus",
        "temperature": 0.1
    }
}

# 加载大模型
def get_model(model_name: str = "qwen3.5-plus") -> ChatOpenAI:
    """获取大模型实例
    
    Args:
        model_name: 模型名称
        
    Returns:
        大模型实例
    """
    config = MODEL_CONFIG.get(model_name)
    if not config:
        raise ValueError(f"不支持的模型: {model_name}")
    
    return ChatOpenAI(**config)

# Agent配置
AGENT_CONFIG = {
    "default_model": "qwen3.5-plus",
    "advanced_model": "qwen3.5-plus",
    "max_conversation_history": 20,
    "checkpointer": InMemorySaver(),
    "thread_id": "geology_report_agent",
    "thread_id_entity": "get_entity_agent"
}

# 工具配置
TOOLS_CONFIG = {
    "rag_retriever": {
        "enabled": True,
        "k": 5
    },
    "report_generator": {
        "enabled": True,
        "template_path": "templates/geology_report_template.md"
    }
}
