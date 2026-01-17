import sys
import os


# 将项目根目录添加到sys.path中
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_openai import ChatOpenAI
from config.agent_config import get_model,AGENT_CONFIG
from config import prompts
from langchain.agents import create_agent
from typing import List, Dict, Any

class TestAgent:
    def __init__(self):
        # 加载模型
        self.default_model = get_model(AGENT_CONFIG["default_model"])
        self.advanced_model = get_model(AGENT_CONFIG["advanced_model"])

        # 初始化Agent
        self.agent = self._create_agent()

    def _create_agent(self):
        """创建Agent"""
        tools = self._create_agent_tools()
        return create_agent(
            model=self.default_model,
            tools=tools,
            middleware=[],
            system_prompt=prompts.SYSTEM_PROMPT,
            checkpointer=AGENT_CONFIG["checkpointer"]
        )

    def _create_agent_tools(self) -> List:
        """创建Agent工具列表"""
        tools = []

        return tools


if __name__ == "__main__":
    test_agent = TestAgent()
    query = """
    你是一个幽默大师，给我讲一个笑话
    """
    anwser = test_agent.agent.invoke(
        {"messages": [{"role": "user", "content": query}]},
        config={"configurable": {"thread_id": AGENT_CONFIG["thread_id"]}}
    )
    print(anwser["messages"][-1].content)
