import time
import os
import uuid
import shutil
from pathlib import Path
from typing import List, Optional, Dict
import logging
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import asyncio
from concurrent.futures import ThreadPoolExecutor

# Marker相关导入
from marker.services.openai import OpenAIService
from marker.config.parser import ConfigParser
from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.output import save_output

# 设置Marker日志级别，减少输出
logging.getLogger("marker").setLevel(logging.WARNING)
logging.getLogger("marker.converters").setLevel(logging.WARNING)
logging.getLogger("marker.models").setLevel(logging.WARNING)
logging.getLogger("marker.output").setLevel(logging.WARNING)

# 创建应用实例
app = FastAPI(
    title="Marker PDF解析API",
    description="基于Marker的PDF转Markdown解析服务",
    version="1.0.0"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# 任务状态管理
class TaskStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


# 全局任务存储（生产环境建议使用Redis等）
tasks: Dict[str, dict] = {}

# 临时文件目录
TEMP_DIR = Path("/root/地质报告/tmp/marker_api")
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# 输出目录
OUTPUT_BASE_DIR = Path("/root/地质报告/data/api_output")
OUTPUT_BASE_DIR.mkdir(parents=True, exist_ok=True)


class TaskInfo(BaseModel):
    task_id: str
    status: str
    created_at: str
    completed_at: Optional[str] = None
    result: Optional[dict] = None
    error: Optional[str] = None


class ParseResult(BaseModel):
    success: bool
    message: str
    output_path: Optional[str] = None
    stats: Optional[dict] = None


class MarkerPDFParserAPI:
    """
    Marker PDF解析器API包装类
    """

    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.model_dict = None
        self.converter = None
        self._initialize_models()

    def _initialize_models(self):
        """初始化Marker模型"""
        try:
            self.logger.info("🔧 初始化Marker模型...")

            config = {
                "output_format": "markdown",
                "force_ocr": True,
                "use_llm": False,
                "openai_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "openai_api_key": "sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6",
                "llm_service": "marker.services.openai.OpenAIService",
                "openai_model": "qwen-flash",
                "lowres_image_dpi": 150,
                "highres_image_dpi": 240,
            }

            config_parser = ConfigParser(config)

            self.model_dict = create_model_dict()
            self.converter = PdfConverter(
                config=config_parser.generate_config_dict(),
                artifact_dict=self.model_dict,
                processor_list=config_parser.get_processors(),
                renderer=config_parser.get_renderer(),
                llm_service=config_parser.get_llm_service()
            )

            self.logger.info("✅ Marker模型初始化完成")
        except Exception as e:
            self.logger.error(f"❌ 模型初始化失败: {e}")
            raise

    def parse_single_pdf(self, pdf_path: Path, output_dir: Path) -> dict:
        """
        解析单个PDF文件

        Args:
            pdf_path: PDF文件路径
            output_dir: 输出目录

        Returns:
            解析结果字典
        """
        try:
            self.logger.info(f"📖 正在解析: {pdf_path.name}")
            print(pdf_path)

            # 解析PDF
            rendered = self.converter(str(pdf_path))

            # 保存输出
            save_output(
                rendered=rendered,
                output_dir=str(output_dir),
                fname_base=pdf_path.stem
            )

            return {
                "success": True,
                "message": "解析成功",
                "output_dir": str(output_dir),
                "files": [f.name for f in output_dir.iterdir()]
            }

        except Exception as e:
            self.logger.error(f"❌ 解析失败: {pdf_path.name}, 错误: {e}")
            return {
                "success": False,
                "message": f"解析失败: {str(e)}",
                "error": str(e)
            }

    def parse_multiple_pdfs(self, pdf_paths: List[Path], output_base_dir: Path) -> dict:
        """
        批量解析多个PDF文件

        Args:
            pdf_paths: PDF文件路径列表
            output_base_dir: 输出基础目录

        Returns:
            批量解析统计结果
        """
        total = len(pdf_paths)
        success_count = 0
        error_count = 0

        results = {}

        for idx, pdf_path in enumerate(pdf_paths, 1):
            try:
                self.logger.info(f"📖 [{idx}/{total}] 正在解析: {pdf_path.name}")

                # 创建输出子目录
                output_subdir = output_base_dir / pdf_path.stem
                output_subdir.mkdir(parents=True, exist_ok=True)

                # 解析PDF
                result = self.parse_single_pdf(pdf_path, output_subdir)

                if result["success"]:
                    success_count += 1
                    results[pdf_path.name] = result
                else:
                    error_count += 1
                    results[pdf_path.name] = result

            except Exception as e:
                self.logger.error(f"❌ 处理失败: {pdf_path.name}, 错误: {e}")
                error_count += 1
                results[pdf_path.name] = {
                    "success": False,
                    "message": f"处理失败: {str(e)}",
                    "error": str(e)
                }

        return {
            "total": total,
            "success": success_count,
            "error": error_count,
            "results": results
        }


# 创建全局解析器实例
parser = MarkerPDFParserAPI()

# 异步任务执行器
executor = ThreadPoolExecutor(max_workers=2)  # 限制并发数，避免资源耗尽


async def run_in_executor(func, *args):
    """在执行器中运行同步函数"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(executor, func, *args)


@app.post("/api/parse/single", response_model=ParseResult)
async def parse_single_pdf(
        file: UploadFile = File(...),
        background_tasks: BackgroundTasks = None
):
    """
    上传并解析单个PDF文件

    - **file**: PDF文件
    """
    try:
        # 生成任务ID
        task_id = str(uuid.uuid4())

        # 保存上传的文件
        file_path = TEMP_DIR / f"{task_id}_{file.filename}"

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # 验证是否为PDF文件
        if not file_path.suffix.lower() == '.pdf':
            file_path.unlink()
            raise HTTPException(status_code=400, detail="仅支持PDF文件")

        # 创建输出目录
        output_dir = OUTPUT_BASE_DIR / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # 记录任务
        tasks[task_id] = {
            "task_id": task_id,
            "status": TaskStatus.PROCESSING,
            "created_at": datetime.now().isoformat(),
            "file_name": file.filename
        }

        # 在后台执行解析
        async def process_task():
            try:
                result = await run_in_executor(parser.parse_single_pdf, file_path, output_dir)

                tasks[task_id].update({
                    "status": TaskStatus.COMPLETED,
                    "completed_at": datetime.now().isoformat(),
                    "result": result
                })

                # 清理临时文件
                if file_path.exists():
                    file_path.unlink()

            except Exception as e:
                tasks[task_id].update({
                    "status": TaskStatus.FAILED,
                    "completed_at": datetime.now().isoformat(),
                    "error": str(e)
                })
                logger.error(f"任务 {task_id} 处理失败: {e}")

        background_tasks.add_task(process_task)

        return ParseResult(
            success=True,
            message=f"任务已提交，任务ID: {task_id}",
            output_path=str(output_dir)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"上传文件失败: {e}")
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")


@app.post("/api/parse/batch", response_model=ParseResult)
async def parse_batch_pdfs(
        files: List[UploadFile] = File(...),
        background_tasks: BackgroundTasks = None
):
    """
    批量上传并解析多个PDF文件

    - **files**: 多个PDF文件
    """
    try:
        # 生成任务ID
        task_id = str(uuid.uuid4())

        # 保存上传的文件
        pdf_paths = []
        for file in files:
            if not file.filename.lower().endswith('.pdf'):
                continue

            file_path = TEMP_DIR / f"{task_id}_{file.filename}"

            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)

            pdf_paths.append(file_path)

        if not pdf_paths:
            raise HTTPException(status_code=400, detail="没有有效的PDF文件")

        # 创建输出目录
        output_dir = OUTPUT_BASE_DIR / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # 记录任务
        tasks[task_id] = {
            "task_id": task_id,
            "status": TaskStatus.PROCESSING,
            "created_at": datetime.now().isoformat(),
            "file_count": len(pdf_paths)
        }

        # 在后台执行批量解析
        async def process_batch_task():
            try:
                result = await run_in_executor(parser.parse_multiple_pdfs, pdf_paths, output_dir)

                tasks[task_id].update({
                    "status": TaskStatus.COMPLETED,
                    "completed_at": datetime.now().isoformat(),
                    "result": result
                })

                # 清理临时文件
                for pdf_path in pdf_paths:
                    if pdf_path.exists():
                        pdf_path.unlink()

            except Exception as e:
                tasks[task_id].update({
                    "status": TaskStatus.FAILED,
                    "completed_at": datetime.now().isoformat(),
                    "error": str(e)
                })
                logger.error(f"批量任务 {task_id} 处理失败: {e}")

        background_tasks.add_task(process_batch_task)

        return ParseResult(
            success=True,
            message=f"批量任务已提交，任务ID: {task_id}, 文件数: {len(pdf_paths)}",
            output_path=str(output_dir),
            stats={"total_files": len(pdf_paths)}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"批量上传失败: {str(e)}")


@app.get("/api/task/{task_id}", response_model=TaskInfo)
async def get_task_status(task_id: str):
    """
    获取任务状态

    - **task_id**: 任务ID
    """
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="任务不存在")

    task_info = tasks[task_id]
    return TaskInfo(**task_info)


@app.get("/api/task/{task_id}/result")
async def get_task_result(task_id: str):
    """
    获取任务结果

    - **task_id**: 任务ID
    """
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="任务不存在")

    task_info = tasks[task_id]

    if task_info["status"] == TaskStatus.PENDING:
        return {"status": "pending", "message": "任务等待中"}

    if task_info["status"] == TaskStatus.PROCESSING:
        return {"status": "processing", "message": "任务处理中"}

    if task_info["status"] == TaskStatus.FAILED:
        return {
            "status": "failed",
            "message": "任务失败",
            "error": task_info.get("error", "未知错误")
        }

    # 任务完成，返回结果
    return {
        "status": "completed",
        "message": "任务完成",
        "result": task_info.get("result", {})
    }


@app.get("/api/task/{task_id}/download_md")
async def download_task_result_md(task_id: str):
    """
    下载任务结果文件中的markdown文件

    - **task_id**: 任务ID
    """
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="任务不存在")

    task_info = tasks[task_id]

    if task_info["status"] != TaskStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="任务未完成，无法下载")

    output_dir = OUTPUT_BASE_DIR / task_id

    if not output_dir.exists():
        raise HTTPException(status_code=404, detail="输出目录不存在")

    # 创建zip文件
    import zipfile
    from io import BytesIO

    zip_buffer = BytesIO()
    md_count = 0
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                file_path = Path(root) / file
                # 只压缩Markdown文件
                if file_path.suffix.lower() != '.md':
                    continue
                arcname = file_path.relative_to(output_dir)
                zip_file.write(file_path, arcname)
                md_count += 1

    if md_count == 0:
        raise HTTPException(status_code=404, detail="未找到Markdown文件")
    zip_buffer.seek(0)
    logger.info(f"📦 任务 {task_id} 下载: 压缩了 {md_count} 个Markdown文件")

    # return FileResponse(
    #     path=zip_buffer,
    #     filename=f"marker_result_{task_id}.zip",
    #     media_type="application/zip"
    # )
    # return Response(
    #     content=zip_buffer.getvalue(),
    #     media_type="application/zip",
    #     headers={
    #         "Content-Disposition": f"attachment; filename=marker_md_{task_id}.zip"
    #     }
    # )
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=marker_md_{task_id}.zip",
            "Content-Length": str(zip_buffer.getbuffer().nbytes)
        }
    )


@app.get("/api/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "healthy",
        "service": "Marker PDF Parser API",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/api/tasks")
async def list_tasks(limit: int = Query(10, description="返回最近的任务数量")):
    """
    列出最近的任务

    - **limit**: 返回的任务数量限制
    """
    sorted_tasks = sorted(
        tasks.items(),
        key=lambda x: x[1].get("created_at", ""),
        reverse=True
    )[:limit]

    return {
        "total_tasks": len(tasks),
        "recent_tasks": [
            {
                "task_id": task_id,
                "status": task_info["status"],
                "created_at": task_info["created_at"],
                "completed_at": task_info.get("completed_at")
            }
            for task_id, task_info in sorted_tasks
        ]
    }


if __name__ == "__main__":
    import uvicorn

    logger.info("🚀 启动Marker PDF解析API服务...")
    logger.info(f"📁 临时文件目录: {TEMP_DIR}")
    logger.info(f"📁 输出目录: {OUTPUT_BASE_DIR}")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=9527,
        log_level="info"
    )