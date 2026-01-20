from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# 导入agent相关模块
import sys
import os

# 将项目根目录添加到sys.path中
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agent.agent import TestAgent
from config.agent_config import AGENT_CONFIG

app = FastAPI()
# 挂载静态文件目录
app.mount("/static", StaticFiles(directory="static"), name="static")

# 延迟初始化TestAgent
test_agent = None

def get_test_agent():
    """获取TestAgent实例"""
    global test_agent
    if test_agent is None:
        test_agent = TestAgent()
    return test_agent

# 配置模板目录
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """主页面"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/chat")
async def chat(request: Request):
    """聊天接口 - 接入大模型的位置"""
    try:
        data = await request.json()
        user_message = data.get("message", "")
        
        # 获取TestAgent实例
        agent_instance = get_test_agent()
        
        # 调用agent获取回复
        bot_response = agent_instance.agent.invoke(
            {"messages": [{"role": "user", "content": user_message}]},
            config={"configurable": {"thread_id": AGENT_CONFIG["thread_id"]}}
        )
        
        # 提取回复内容
        response_content = bot_response["messages"][-1].content
        # 返回前端期望的格式
        return {"response": response_content}
    except Exception as e:
        # 捕获所有异常，返回JSON格式的错误信息
        return {"response": f"抱歉，出现了错误：{str(e)}"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8082)
    # 启动后，访问 http://127.0.0.1:8082 即可使用