import torch
from vector_store import MilvusVectorStore
from typing import List, Dict, Any

class Retriever:
    def __init__(self,
                 collection_name="ds_documents",
                 ):
        self.milvus_vector_store = MilvusVectorStore(collection_name=collection_name)
        
    def retrieve(self, qurey: str, top_k: int = 3)-> List[Dict[str, Any]]:
        # 加载 Milvus
        vector_store = self.milvus_vector_store.load_milvus_collections()
        retrieved_docs = vector_store.similarity_search(qurey, top_k=top_k)
        return retrieved_docs

    def retrieve_with_score(self, qurey: str, top_k: int = 3) -> List[tuple[Dict[str, Any], float]]:
        # 加载 Milvus
        vector_store = self.milvus_vector_store.load_milvus_collections()
        retrieved_docs_with_score = vector_store.similarity_search_with_score(qurey, top_k=top_k)
        return retrieved_docs_with_score


if __name__ == "__main__":
    retriever = Retriever()
    ret = retriever.retrieve("我想修改《恒益煤业张城梁治理区生态环境恢复综合治理方案》的第 3.3 治理目标 小节，原因是项目内人均年纯收入的预期提高，原方案过于保守，请做出调整。以markdown格式输出。")
    print(ret)