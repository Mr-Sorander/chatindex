from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from langchain_core.prompts import PromptTemplate


import sys
import os
import json

# 将项目根目录添加到sys.path中
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
# 导入agent相关模块
from agent.agent import TestAgent,GetEntityAgent
from config.agent_config import AGENT_CONFIG
from config.prompts import GET_ENTITY_PROMPT
from rag.retriever import Retriever

# 配置日志
import logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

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

        """
        ================================================= 召回文档 ===================================================
        """
        try:
            retriever = Retriever()
            # retriever = get_retriever()
            logger.info("Retriever初始化成功")
        except Exception as init_error:
            logger.error(f"Retriever初始化失败: {str(init_error)}")
            return {"response": f"系统初始化错误：{str(init_error)}"}

        try:
            # 获取上传文档的实体字典
            entity_dict_from_all_file = retriever.get_meta_dict()
            logger.info(f"上传文档的实体字典为: {entity_dict_from_all_file}")
        except Exception as meta_error:
            logger.error(f"获取元数据字典失败: {str(meta_error)}")
            return {"response": f"获取文档信息失败：{str(meta_error)}"}

        # 填充实体抽取Agent的提示词模板
        sys_prompt = PromptTemplate.from_template(GET_ENTITY_PROMPT)
        sys_prompt = sys_prompt.format(user_query=user_message, entity_dict=entity_dict_from_all_file)
        try:
            get_entity_agent = GetEntityAgent(prompt_format=sys_prompt)
            anwser = get_entity_agent.agent.invoke(
                {"role": "user", "content": user_message},
                config={"configurable": {"thread_id": AGENT_CONFIG["thread_id_entity"]}},
            )
            logger.info(f"实体抽取结果: {anwser["messages"][-1].content}")
            entity_dict_from_qurey = json.loads(anwser["messages"][-1].content)
        except Exception as entity_error:
            logger.error(f"实体抽取失败: {str(entity_error)}")
            return {"response": f"实体识别失败：{str(entity_error)}"}

        # 根据实体抽取结果召回文档
        try:
            rag_text_from_qurey = retriever.retrieve_with_user_qurey(entity_dict=entity_dict_from_qurey)
        except Exception as retrieve_error:
            logger.error(f"文档召回失败: {str(retrieve_error)}")

        """
        ================================================ 
        """
        # 获取TestAgent实例
        agent_instance = get_test_agent()
        # 构建最终的用户消息
        if len(rag_text_from_qurey) > 50:
            final_message = f"请根据以下文档：{rag_text_from_qurey} 回答提问: {user_message}"
            logger.info("🤖 使用RAG增强回答")
        else:
            final_message = user_message
            logger.info("🤖 直接回答（无相关文档）")
        # if len(rag_text_from_qurey) > 50:
        #     user_message ="请根据以下文档：" + rag_text_from_qurey + "回答提问:" + user_message

        # 调用agent获取回复
        try:
            bot_response = agent_instance.agent.invoke(
                {"messages": [{"role": "user", "content": final_message}]},
                config={"configurable": {"thread_id": AGENT_CONFIG["thread_id"]}}
            )
            # 提取回复内容
            response_content = bot_response["messages"][-1].content
            # 返回前端期望的格式
            return {"response": response_content}
        except Exception as agent_error:
            logger.error(f"❌ Agent调用失败: {str(agent_error)}", exc_info=True)
            return {"response": f"AI服务调用失败：{str(agent_error)}"}
    except Exception as e:
        # 捕获所有异常，返回JSON格式的错误信息
        return {"response": f"抱歉，出现了错误：{str(e)}"}

@app.post("/api/upload")
async def upload_files(request: Request):
    """文件上传接口"""
    try:
        # 解析表单数据
        from fastapi import UploadFile, File
        form_data = await request.form()
        files = form_data.getlist("files")
        
        if not files:
            return {"success": False, "error": "没有文件被上传"}
        
        # 创建上传目录
        import datetime
        today = datetime.datetime.now().strftime("%Y%m%d")
        upload_dir = os.path.join("data", f"data_{today}", "upload")
        os.makedirs(upload_dir, exist_ok=True)
        
        # 保存文件
        uploaded_files = []
        existing_files = []
        
        for file in files:
            # 检查文件是否已存在
            file_path = os.path.join(upload_dir, file.filename)
            if os.path.exists(file_path):
                existing_files.append(file.filename)
                continue
            
            # 保存文件
            with open(file_path, "wb") as f:
                f.write(await file.read())
            uploaded_files.append(file.filename)
        
        # 处理结果
        if len(existing_files) > 0:
            if len(uploaded_files) == 0:
                return {
                    "success": False, 
                    "error": f"文件已存在：{', '.join(existing_files)}"
                }
            else:
                return {
                    "success": True,
                    "uploaded": len(uploaded_files),
                    "files": uploaded_files,
                    "existing": existing_files,
                    "directory": upload_dir,
                    "warning": f"以下文件已存在，未重新上传：{', '.join(existing_files)}"
                }
        
        return {
            "success": True,
            "uploaded": len(uploaded_files),
            "files": uploaded_files,
            "directory": upload_dir
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8083)
    # 启动后，访问 http://127.0.0.1:8083 即可使用


