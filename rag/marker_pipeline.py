
import sys
import time

import logging

from pathlib import Path
from datetime import datetime

from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import zipfile
from io import BytesIO
from config.marker_config import MARKER_CONFIGS

# === 配置日志 ===
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

if not logger.handlers:
    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)

    # 文件 handler（保留历史日志）
    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"marker_pipeline_{datetime.now().strftime('%Y%m%d')}.log"

    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)

    # 格式化器
    formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(formatter)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)


class MarkerPipeline:
    """Marker自动化流水线处理器"""

    def __init__(self
                 , marker_host = MARKER_CONFIGS["marker_host"]
                 , marker_port = MARKER_CONFIGS["marker_port"]
                 , max_workers: int = 2):
        """
        初始化流水线

        Args:
            marker_host: Marker API服务器IP
            marker_port: Marker API服务器端口
            max_workers: 最大并发处理数
        """
        self.marker_host = marker_host
        self.marker_port = marker_port
        self.base_url = f'http://{marker_host}:{marker_port}'
        self.max_workers = max_workers
        self.executor = ThreadPoolExecutor(max_workers=max_workers)

        logger.info(f"🔧 初始化 Marker 流水线")
        logger.info(f"   服务器: {self.base_url}")
        logger.info(f"   并发数: {max_workers}")

    def upload_to_marker(self, pdf_files: list) -> str:
        """上传PDF到Marker API"""
        if not pdf_files:
            raise ValueError("没有可上传的PDF文件")

        logger.info(f"📤 上传 {len(pdf_files)} 个PDF文件到Marker API...")

        # 构建文件列表
        files = []
        for pdf_path in pdf_files:
            try:
                files.append(('files', (pdf_path.name, open(pdf_path, 'rb'), 'application/pdf')))
            except Exception as e:
                logger.error(f"❌ 无法打开文件 {pdf_path.name}: {e}")
                raise

        try:
            response = requests.post(
                f'{self.base_url}/api/parse/batch',
                files=files,
                timeout=300
            )

            # 关闭文件句柄
            for _, (_, file_obj, _) in files:
                file_obj.close()

            if response.status_code == 200:
                result = response.json()
                task_id = result['output_path'].split('/')[-1]
                logger.info(f"✅ 上传成功，任务ID: {task_id}")
                return task_id
            else:
                raise Exception(f"上传失败，状态码: {response.status_code}, {response.text}")

        except requests.exceptions.Timeout:
            raise Exception("上传超时（300秒）")
        except requests.exceptions.ConnectionError:
            raise Exception(f"无法连接到服务器: {self.base_url}")
        except Exception as e:
            raise Exception(f"上传失败: {e}")

    # def wait_for_completion(self, task_id: str, interval: int = 5) -> bool:
    #     """等待任务完成"""
    #     logger.info(f"⏳ 等待任务 {task_id} 完成...")
    #
    #     while True:
    #         try:
    #             response = requests.get(f'{self.base_url}/api/task/{task_id}', timeout=30)
    #             if response.status_code == 200:
    #                 status = response.json()
    #                 current_status = status.get('status', 'unknown')
    #
    #                 if current_status == 'completed':
    #                     logger.info("✅ 任务完成！")
    #                     return True
    #                 elif current_status == 'failed':
    #                     error_msg = status.get('error', '未知错误')
    #                     raise Exception(f"任务失败: {error_msg}")
    #                 elif current_status in ['pending', 'processing']:
    #                     logger.info(f"   状态: {current_status}...")
    #                     time.sleep(interval)
    #                 else:
    #                     logger.warning(f"⚠️  未知状态: {current_status}")
    #                     time.sleep(interval)
    #             else:
    #                 logger.warning(f"⚠️  查询状态失败，状态码: {response.status_code}")
    #                 time.sleep(interval)
    #
    #         except Exception as e:
    #             raise Exception(f"查询任务状态失败: {e}")

    def wait_for_completion(self, task_id: str, interval: int = 5, timeout: int = 3600) -> bool:
        """
        等待任务完成（优化版：减少日志输出）

        Args:
            task_id: 任务ID
            interval: 轮询间隔（秒）
            timeout: 超时时间（秒），默认1小时
        """
        logger.info(f"⏳ 等待任务 {task_id} 完成 (轮询间隔: {interval}s, 超时: {timeout}s)")

        last_status = None
        last_heartbeat = time.time()
        heartbeat_interval = 120  # 每120秒输出一次心跳
        start_time = time.time()

        while True:
            # 检查超时
            if time.time() - start_time > timeout:
                raise TimeoutError(f"任务 {task_id} 等待超时 ({timeout}秒)")

            try:
                response = requests.get(
                    f'{self.base_url}/api/task/{task_id}',
                    timeout=30
                )

                if response.status_code == 200:
                    status = response.json()
                    current_status = status.get('status', 'unknown')
                    elapsed = time.time() - start_time

                    # ✅ 1. 状态变化时输出
                    if current_status != last_status:
                        if current_status == 'completed':
                            logger.info(f"✅ 任务 {task_id} 完成！(耗时: {elapsed:.1f}s)")
                            return True
                        elif current_status == 'failed':
                            error_msg = status.get('error', '未知错误')
                            raise Exception(f"任务失败: {error_msg}")
                        else:
                            logger.info(f"🔄 状态更新: {last_status} → {current_status} (耗时: {elapsed:.1f}s)")
                            last_status = current_status

                    # ✅ 2. 定时心跳（避免长时间无输出）
                    if time.time() - last_heartbeat > heartbeat_interval:
                        logger.info(
                            f"💓 心跳: 任务 {task_id} 仍在处理中 (状态: {current_status}, 耗时: {elapsed:.1f}s)")
                        last_heartbeat = time.time()

                    time.sleep(interval)

                else:
                    logger.warning(f"⚠️  查询状态失败，状态码: {response.status_code}")
                    time.sleep(interval)

            except requests.exceptions.Timeout:
                logger.warning("⚠️  状态查询超时，重试中...")
                time.sleep(interval)
            except Exception as e:
                raise Exception(f"查询任务状态失败: {e}")

    def download_and_extract(self, task_id: str, output_dir: Path) -> list:
        """下载并解压结果到指定目录"""
        logger.info(f"📥 下载任务 {task_id} 的结果...")

        response = requests.get(
            f'{self.base_url}/api/task/{task_id}/download_md',
            timeout=300
        )

        if response.status_code != 200:
            raise Exception(f"下载失败，状态码: {response.status_code}, {response.text}")

        logger.info(f"✅ 下载成功，大小: {len(response.content) / 1024:.2f} KB")

        # 创建输出目录
        output_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"📁 目标目录: {output_dir}")

        # 解压到目录
        saved_files = []
        with zipfile.ZipFile(BytesIO(response.content), 'r') as zip_ref:
            for zip_info in zip_ref.infolist():
                if zip_info.is_dir():
                    continue
                # 文件名去除uuid
                name_without_uuid = (Path(zip_info.filename).name).split('_', 1)[1] # 只分割第一次出现的'_'
                target_file = output_dir / name_without_uuid
                target_file.parent.mkdir(parents=True, exist_ok=True)

                with zip_ref.open(zip_info) as source, open(target_file, 'wb') as target:
                    target.write(source.read())

                saved_files.append(target_file)
                logger.info(f"  ✅ {zip_info.filename}")

        logger.info(f"📦 解压完成，共保存 {len(saved_files)} 个文件")
        return saved_files

    # def execute_post_script(self, script_path: Path, **kwargs):
    #     """
    #     执行后续Python脚本
    #
    #     Args:
    #         script_path: 脚本路径
    #         **kwargs: 传递给脚本的参数（通过环境变量或命令行参数）
    #     """
    #     if not script_path.exists():
    #         logger.warning(f"⚠️  后续脚本不存在: {script_path}")
    #         return
    #
    #     logger.info(f"🐍 执行后续脚本: {script_path}")
    #
    #     try:
    #         # 构建环境变量（传递给子进程）
    #         env = os.environ.copy()
    #         for key, value in kwargs.items():
    #             env[f"MARKER_{key.upper()}"] = str(value)
    #
    #         # 执行脚本
    #         result = subprocess.run(
    #             [sys.executable, str(script_path)],
    #             env=env,
    #             capture_output=True,
    #             text=True,
    #             timeout=300  # 5分钟超时
    #         )
    #
    #         if result.returncode == 0:
    #             logger.info("✅ 脚本执行成功")
    #             if result.stdout:
    #                 for line in result.stdout.strip().split('\n'):
    #                     logger.info(f"   [stdout] {line}")
    #         else:
    #             logger.error(f"❌ 脚本执行失败，返回码: {result.returncode}")
    #             if result.stderr:
    #                 for line in result.stderr.strip().split('\n'):
    #                     logger.error(f"   [stderr] {line}")
    #             raise Exception(f"脚本执行失败: {result.stderr}")
    #
    #     except subprocess.TimeoutExpired:
    #         raise Exception("脚本执行超时（300秒）")
    #     except Exception as e:
    #         raise Exception(f"执行脚本失败: {e}")

    def process_folder(self, folder_path: Path, output_base_dir: Path):
        """
        处理单个文件夹的完整流水线

        流程：上传 → 等待 → 下载 → 解压

        Args:
            folder_path: 包含PDF的文件夹
            output_base_dir: 输出基础目录
        """
        try:
            logger.info("=" * 70)
            logger.info(f"🚀 开始处理文件夹: {folder_path.name}")
            logger.info("=" * 70)

            # 1. 收集PDF文件
            pdf_files = [f for f in folder_path.iterdir() if f.is_file() and f.suffix.lower() == '.pdf']
            # pdf_files = list(folder_path.glob("*.pdf")) + list(folder_path.glob("*.PDF"))

            if not pdf_files:
                logger.warning(f"⚠️  文件夹 {folder_path.name} 中没有PDF文件，跳过")
                return

            logger.info(f"📁 找到 {len(pdf_files)} 个PDF文件")

            # 检测该文件是否已经被marker解析过，不重复解析
            existing_md_files = {
                f.stem for f in output_base_dir.iterdir()
                if f.is_file() and f.suffix.lower() == '.md'
            }

            filtered_pdf_files = []
            skipped_count = 0

            for pdf in pdf_files:
                pdf_stem = pdf.stem  # 不含扩展名的文件名（如 "report"）

                # 检查是否存在同名 Markdown
                if pdf_stem in existing_md_files:
                    logger.info(f"跳过已被Marker解析过的文件: {pdf_stem}")
                    skipped_count += 1
                    continue

                filtered_pdf_files.append(pdf)

            pdf_files = filtered_pdf_files

            if skipped_count > 0:
                logger.info(f"ℹ️  共跳过 {skipped_count} 个已处理/重复的文件")

            if not pdf_files:
                logger.warning(f"⚠️  文件夹 {folder_path.name} 中所有PDF文件均已处理，跳过本次操作")
                return
            # === 重复检测结束 ===

            logger.info(f"📥 实际需处理: {len(pdf_files)} 个PDF文件")

            # 2. 上传到Marker API
            task_id = self.upload_to_marker(pdf_files)

            # 3. 等待解析完成
            self.wait_for_completion(task_id)

            # 4. 下载并解压到新文件夹
            # today = datetime.now().strftime("%Y%m%d")
            # output_dir = output_base_dir / f"data_{today}" / "marker" / folder_path.name
            output_dir = output_base_dir
            saved_files = self.download_and_extract(task_id, output_dir)

            logger.info("=" * 70)
            logger.info(f"🎉 文件夹 {folder_path.name} 处理完成！")
            logger.info(f"   输出位置: {output_dir}")
            logger.info("=" * 70)

        except Exception as e:
            logger.exception(f"❌ 处理文件夹 {folder_path.name} 时发生错误: {e}")
            raise



if __name__ == "__main__":
    marker_pipeline = MarkerPipeline()
    marker_pipeline.process_folder(folder_path=MARKER_CONFIGS["upload_dir"], output_base_dir=MARKER_CONFIGS["marker_dir"])
    # marker_pipeline.download_and_extract(task_id='1e699c5c-45c5-4375-919e-b10d860a6ef9',output_dir=MARKER_CONFIGS["output_dir"])