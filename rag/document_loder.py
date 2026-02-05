import logging
from typing import List,Dict,Any
from langchain_core.documents import Document
from langchain_community.document_loaders import DirectoryLoader, TextLoader,CSVLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter,MarkdownHeaderTextSplitter

import os
from pathlib import Path
from rag.data_clean import DsMarkdownCleaner


# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DocumentLoader:
    def __init__(self, directory: str):
        self.directory = directory
        # self.text_splitter = self.split_documents()

    def markdown_loader(self) -> List[Document]:
        """加载Markdown文件"""
        loader = DirectoryLoader(self.directory,
                                glob="*.md", 
                                loader_cls=TextLoader,
                                loader_kwargs={"encoding": "utf-8"},
                                recursive=True,
                                show_progress=True,
                                )
        return loader.load()

    def txt_loader(self) -> List[Document]:
        """加载txt文件"""
        loader = DirectoryLoader(self.directory,
                                glob="*.txt", 
                                loader_cls=TextLoader,
                                loader_kwargs={"encoding": "utf-8"},
                                recursive=True,
                                show_progress=True,
                                )
        return loader.load()

    def docx_loader(self) -> List[Document]:
        """加载txt文件"""
        loader = DirectoryLoader(self.directory,
                                glob="*.docx",
                                loader_cls=TextLoader,
                                loader_kwargs={"encoding": "utf-8"},
                                recursive=True,
                                show_progress=True,
                                )
        return loader.load()

    def csv_loader(self) -> List[Document]:
        """加载csv文件"""
        loader = DirectoryLoader(self.directory,
                                glob="*.csv", 
                                loader_cls=CSVLoader,
                                loader_kwargs={"encoding": "utf-8"},
                                recursive=True,
                                show_progress=True,
                                )
        return loader.load()

    def load_all_docs(self) -> List[Document]:
        """加载所有文件"""
        if not os.path.exists(self.directory):
            logger.error(f"目录不存在: {self.directory}")
            return []

        all_docs = []
        all_docs.extend(self.markdown_loader())
        all_docs.extend(self.txt_loader())
        all_docs.extend(self.csv_loader())
        all_docs.extend(self.docx_loader())
        return all_docs

    def process_documents(self, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """处理文档块，添加元数据和预处理
        
        Args:
            documents: 原始文档块列表
            
        Returns:
            处理后的文档块列表
        """
        processed_docs = []
        
        for doc in documents:
            # 添加地质文档特定的元数据
            processed_doc = doc.copy()
            processed_doc.metadata["document_category"] = "geology"
            processed_doc.metadata["document_name"] = Path(processed_doc.metadata['source']).stem # 取文件名
            processed_doc.metadata["documnet_type"] = Path(processed_doc.metadata['source']).suffix # 取文件扩展名
            # 可以添加更多预处理逻辑
            processed_docs.append(processed_doc)
        return processed_docs


    def split_markdown_files_old(self, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        headers_to_split_on = [
            ("#", "Header 1"),
            ("##", "Header 2"),
            ("###", "Header 3")
        ]

        splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=headers_to_split_on,
            strip_headers=True
        )
        all_docs = []
        for doc in documents:  # 每个文档单独处理
            if doc.metadata['documnet_type'] == ".md" or doc.metadata['documnet_type'] == "md":

                splitdoc = splitter.split_text(doc.page_content)
                for i in splitdoc:
                    (i.metadata).update(doc.metadata)
                all_docs.extend(splitdoc)
        return all_docs

    def split_markdown_files(self, documents: List[Dict[str, Any]], max_chunk_length: int = 8192) -> List[
        Dict[str, Any]]:
        """
        分割 Markdown 文件

        Args:
            documents: 包含文档内容的字典列表
            max_chunk_length: 单个 chunk 的最大长度，默认 8192
        """
        headers_to_split_on = [
            ("#", "Header1"),
            ("##", "Header2"),
            ("###", "Header3")
        ]

        # 主分割器 - 按标题分割
        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=headers_to_split_on,
            strip_headers=False # 保留标题
        )

        # 二级分割器 - 当 chunk 过长时进行二次分割
        secondary_splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_chunk_length,
            chunk_overlap=0,  # 保留一些上下文重叠
            separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]
        )

        all_docs = []
        for doc in documents:
            if doc.metadata['documnet_type'] == ".md" or doc.metadata['documnet_type'] == "md":
                # 第一次分割：按标题分割
                split_docs = header_splitter.split_text(doc.page_content)

                for split_doc in split_docs:
                    # 更新元数据
                    split_doc.metadata.update(doc.metadata)

                    # 检查长度是否超过设定值
                    if len(split_doc.page_content) > max_chunk_length:
                        # 如果超过最大长度，进行二次分割
                        secondary_splits = secondary_splitter.split_documents([split_doc])
                        all_docs.extend(secondary_splits)
                    else:
                        # 如果没有超过最大长度，直接添加
                        all_docs.append(split_doc)

        return all_docs

if __name__ == "__main__":
    import datetime
    today = datetime.date.today().strftime(format="%Y%m%d")
    cleaner = DsMarkdownCleaner()
    # 批量清洗整个目录
    stats = cleaner.clean_batch(
        input_dir=f"/data/data_{today}\marker",
        output_dir=f"/data/data_{today}\clean",
        file_ext=".md"
    )
    # 加载清洗后的文件，并分块
    loader = DocumentLoader(f"D:\唐之刚\pythonProj\chatindex\data\data_{today}\clean")
    docs = loader.load_all_docs() # [Document(metadata={},page_content='......'),
                                  # Document(metadata={},page_content='......')] 一篇文章一个Document数据类
    processed_docs = loader.process_documents(docs) # 增加元数据
    chunks = loader.split_markdown_files(processed_docs)
    logger.info(f"分割完成，共 {len(chunks)} 个块")
    print(chunks[5].metadata)
    print(chunks[5].page_content)

