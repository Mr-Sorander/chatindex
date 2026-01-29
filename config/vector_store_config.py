# MILVUS_HOST = "1.13.20.241"
# URI=f"http://{MILVUS_HOST}:19530"
import datetime
from pymilvus import Collection, FieldSchema, CollectionSchema, DataType
today = datetime.date.today().strftime(format="%Y%m%d")
# 1. 定义 schema
fields = [
    FieldSchema(name="ids", dtype=DataType.INT64, is_primary=True, auto_id=True),
    FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=1024),  # 指定向量维度
    FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=65535),  # 指定文本最大长度
    FieldSchema(name="document_name", dtype=DataType.VARCHAR, max_length=200),
    FieldSchema(name="Header1", dtype=DataType.VARCHAR, max_length=200, nullable=True, default_value="Unknown"),
    FieldSchema(name="Header2", dtype=DataType.VARCHAR, max_length=200, nullable=True, default_value="Unknown"),
    FieldSchema(name="Header3", dtype=DataType.VARCHAR, max_length=200, nullable=True, default_value="Unknown"),
    FieldSchema(name="documnet_type", dtype=DataType.VARCHAR, max_length=10),
    FieldSchema(name="document_category", dtype=DataType.VARCHAR, max_length=10),
    FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=500),
]
schema = CollectionSchema(fields, description=f"ds_data_{today}")
CONFIGS = {
    "URI":f"http://1.13.254.165:19530",
    "COLLECTION_NAME":f"ds_documents_upload_{today}",
    "COLLECTION_SCHEMA": schema,
    "EMBEDDING_MODEL": "text-embedding-v4",
}

import torch
from langchain_openai import OpenAIEmbeddings
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.embeddings import DashScopeEmbeddings

def get_embedding_model(model_name):
    if model_name in(r"/root/岩土知识问答系统/model/bge-m3"):
        embedding_model = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={'device': 'cuda' if torch.cuda.is_available() else 'cpu'},
            encode_kwargs={'normalize_embeddings': True}
        )
    elif model_name in("text-embedding-v1","text-embedding-v2","text-embedding-v3","text-embedding-v4"):
        embedding_model = DashScopeEmbeddings(
            model=model_name,  # Qwen 的 embedding 模型名
            dashscope_api_key="sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6"
        )
    return embedding_model