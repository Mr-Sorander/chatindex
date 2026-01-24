import logging
from typing import List,Dict,Any
from langchain_core.documents import Document
from langchain_community.document_loaders import DirectoryLoader, TextLoader,CSVLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter,MarkdownHeaderTextSplitter
import time
import os
from pathlib import Path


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


    def split_markdown_files(self, documents: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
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

if __name__ == "__main__":
    loader = DocumentLoader("D:\唐之刚\pythonProj\chatindex\data")
    docs = loader.load_all_docs() # [Document(metadata={},page_content='......'),
                                  # Document(metadata={},page_content='......')] 一篇文章一个Document数据类
    processed_docs = loader.process_documents(docs) # 增加元数据
    chunks = loader.split_markdown_files(processed_docs)
    logger.info(f"分割完成，共 {len(chunks)} 个块")
