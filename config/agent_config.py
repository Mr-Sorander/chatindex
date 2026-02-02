# Agent配置文件

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

# 大模型配置
MODEL_CONFIG = {
    "qwen_flash": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6",
        "model": "qwen_flash",
        "temperature": 0.1
    },
    "qwen_plus_latest": {
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key": "sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6",
            "model": "qwen-plus-latest",
            "temperature": 0.1
        },
    "qwen_max": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6",
        "model": "qwen-max",
        "temperature": 0.1
    }
}

# 加载大模型
def get_model(model_name: str = "qwen_flash") -> ChatOpenAI:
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
    "default_model": "qwen_plus_latest",
    "advanced_model": "qwen_max",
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
