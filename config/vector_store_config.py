MILVUS_HOST = "119.45.58.226"
URI=f"http://{MILVUS_HOST}:19530"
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
    elif model_name in("text-embedding-v1","text-embedding-v2"):
        embedding_model = DashScopeEmbeddings(
            model=model_name,  # Qwen 的 embedding 模型名
            dashscope_api_key="sk-bb3b6a5534ec4b46ae2cf0cc155fd0e6"
        )
    return embedding_model