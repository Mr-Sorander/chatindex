import logging
import torch
from pymilvus import Collection, FieldSchema, CollectionSchema, DataType, utility, MilvusClient
from langchain_core.documents import Document
from langchain_milvus import Milvus
import datetime
from typing import List, Dict, Any
import time
import sys
import os



# 将项目根目录添加到sys.path中
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import vector_store_config
from config.vector_store_config import CONFIGS
from rag.document_loder import DocumentLoader
from rag.data_clean import DsMarkdownCleaner

# MILVUS_HOST = vector_store_config.MILVUS_HOST
# URI=f"http://{MILVUS_HOST}:19530"


# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MilvusVectorStore:
    def __init__(self,
                 collection_name: str = CONFIGS["COLLECTION_NAME"],
                 collection_shcema: CollectionSchema | None = CONFIGS["COLLECTION_SCHEMA"],
                 embedding_model: str = CONFIGS["EMBEDDING_MODEL"],
                 uri: str = CONFIGS["URI"]
                 ):
        """
        初始化 Milvus RAG 插入器

        Args:
            collection_name: Milvus 集合名称
            embedding_model: 嵌入模型名称
            drop_old: 是否删除已存在的集合
        """
        self.collection_name = collection_name
        self.collection_shcema = collection_shcema
        self.uri = uri

        # 初始化嵌入模型
        logger.info(f"初始化嵌入模型: {embedding_model}")
        # 根据文件名选择导入方式
        # 使用qwen的embedding模型
        self.embeddings = vector_store_config.get_embedding_model(model_name=embedding_model)
        # 检查 Milvus 连接
        self._check_milvus_connection()

    def get_milvus_client(self):
        return MilvusClient(uri=self.uri)

    def _check_milvus_connection(self):
        """检查 Milvus 连接"""
        try:
            from pymilvus import connections
            connections.connect(
                alias="default",
                uri=self.uri
            )
            logger.info(f"成功连接到 Milvus: {self.uri}")
        except Exception as e:
            logger.error(f"无法连接到 Milvus: {e}")
            raise

    def create_collection(self):
        # 检查 collection 是否已存在
        if utility.has_collection(self.collection_name):
            logger.info(f"Collection '{self.collection_name}' 已存在，跳过创建")
            # 直接加载已存在的 collection
            collection = Collection(name=self.collection_name)
            logger.debug(f"已加载存在的 Collection: {self.collection_name}")
        else:
            logger.info(f"Collection '{self.collection_name}' 不存在，开始创建")
            try:
                # 创建新的 collection
                collection = Collection(name=self.collection_name, schema=self.collection_shcema)
                logger.info(f"Collection '{self.collection_name}' 创建成功")
            except Exception as e:
                logger.error(f"创建 Collection '{self.collection_name}' 失败: {str(e)}")
                raise

    def insert_documents(self,
                        documents: List[Document],
                        batch_size: int = 1000,
                        max_retries: int = 3) -> bool:
        """
        批量插入文档到 Milvus

        Args:
            documents: 要插入的文档列表
            batch_size: 批次大小
            max_retries: 最大重试次数

        Returns:
            bool: 插入是否成功
        """
        logger.info(f"开始插入 {len(documents)} 个文档到 Milvus")
        logger.info(f"批次大小: {batch_size}, 重试次数: {max_retries}")

        start_time = time.time()

        try:
            # 分批处理
            for i in range(0, len(documents), batch_size):
                batch_docs = documents[i:i + batch_size]
                batch_num = i // batch_size + 1
                total_batches = (len(documents) + batch_size - 1) // batch_size

                logger.info(f"处理批次 {batch_num}/{total_batches} (文档 {i+1}-{min(i+batch_size, len(documents))})")

                # 重试机制
                retry_count = 0
                success = False

                while retry_count < max_retries and not success:
                    try:
                        # # 创建或连接向量库
                        # # 【注意】为什么Milvus类不需要创建实例，就可以直接调用类方法from_documents？因为在父类Vectorstore中,定义
                        # # from_documents函数时，使用了装饰器@classmethod（类方法），使得类Milvus可以通过操作from_documents函数 直接返回一个实例
                        # vector_store = Milvus.from_documents(
                        #     documents=batch_docs,
                        #     embedding=self.embeddings,
                        #     collection_name=self.collection_name,
                        #     connection_args={
                        #         "uri": self.uri
                        #     },
                        #     drop_old=(self.drop_old and i == 0)  # 只在第一批次时删除旧集合
                        # )

                        self.create_collection()
                        vector_store = Milvus(
                            embedding_function=self.embeddings,
                            collection_name=self.collection_name,
                            connection_args={"uri": self.uri}
                        )
                        vector_store.add_documents(batch_docs)
                        success = True
                        logger.info(f"批次 {batch_num} 插入成功")

                    except Exception as e:
                        retry_count += 1
                        logger.warning(f"批次 {batch_num} 插入失败 (尝试 {retry_count}/{max_retries}): {e}")

                        if retry_count >= max_retries:
                            logger.error(f"批次 {batch_num} 最终插入失败")
                            raise
                        else:
                            time.sleep(2 ** retry_count)  # 指数退避

                # 显示进度
                progress = min(i + batch_size, len(documents))
                elapsed_time = time.time() - start_time
                rate = progress / elapsed_time if elapsed_time > 0 else 0
                remaining_time = (len(documents) - progress) / rate if rate > 0 else 0

                logger.info(f"进度: {progress}/{len(documents)} ({progress/len(documents)*100:.1f}%)")
                logger.info(f"速率: {rate:.2f} 文档/秒, 预计剩余: {remaining_time/60:.2f} 分钟")

            total_time = time.time() - start_time
            logger.info(f"✅ 所有文档插入完成! 总耗时: {total_time:.2f} 秒")
            logger.info(f"平均速率: {len(documents)/total_time:.2f} 文档/秒")

            return True

        except Exception as e:
            logger.error(f"❌ 插入失败: {e}")
            return False

    def get_collection_stats(self) -> dict:
        pass

    def load_milvus_collections(self):
        vector_store = Milvus(
            embedding_function=self.embeddings,
            connection_args={"uri": self.uri},
            collection_name=self.collection_name,
        )
        return vector_store

if __name__ == "__main__":
    today = datetime.date.today().strftime(format="%Y%m%d")
    cleaner = DsMarkdownCleaner()
    # 批量清洗整个目录
    stats = cleaner.clean_batch(
        input_dir=f"D:\唐之刚\pythonProj\chatindex\data\data_{today}\marker",
        output_dir=f"D:\唐之刚\pythonProj\chatindex\data\data_{today}\clean",
        file_ext=".md"
    )
    # 加载清洗后的文件，并分块
    loader = DocumentLoader(f"D:\唐之刚\pythonProj\chatindex\data\data_{today}\clean")
    docs = loader.load_all_docs()
    processed_docs = loader.process_documents(docs) # 增加元数据
    chunks = loader.split_markdown_files(processed_docs)

    # print(chunks[5].page_content)
    # 后期还可考虑增加chunk级的元数据
    logger.info(f"分割完成，共 {len(chunks)} 个块")

    # 检查是否有块大小超过8192
    # long_strings = [s for s in chunks if len(s.page_content) > 8192]
    # print(len(long_strings))
    # print(long_strings)

    # 创建插入器并插入数据
    inserter = MilvusVectorStore(
        collection_name=CONFIGS["COLLECTION_NAME"],  # 集合名称
    )

    # 执行插入
    success = inserter.insert_documents(
        documents=chunks,
        batch_size=500,  # 根据内存调整批次大小
        max_retries=3
    )

    if success:
        # 显示集合统计
        stats = inserter.get_collection_stats()
        logger.info("插入完成！")
    else:
        logger.error("插入失败，请检查日志")