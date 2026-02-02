import json
import logging
from config.agent_config import AGENT_CONFIG
from vector_store import MilvusVectorStore
from typing import List, Dict, Any
import re
from config.vector_store_config import CONFIGS
from agent.agent import GetEntityAgent

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class Retriever:
    def __init__(self,
                 collection_name=CONFIGS['COLLECTION_NAME'],
                 ):
        self.collection_name = collection_name
        self.milvus_vector_store = MilvusVectorStore(collection_name=collection_name)
        self.client = self.milvus_vector_store.get_milvus_client()
        # 获取collection的元数据
        self.metadata_list = self.get_metadata_list()

        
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

    def get_metadata_list(self):
        """
        Returns:
                返回所有chunks的["document_name", "Header1", "Header2", "Header3"]元数据
        """

        metadata_list = self.client.query(
            collection_name=self.collection_name,
            filter="",
            output_fields=["document_name", "Header1", "Header2", "Header3"],
            limit=16384 # 最大就这么大
        )
        return metadata_list

    def expand_meta_data(self, original_list):
        """
        对上传文件的元数据列表进行数据扩充，用于后续判断qurey中的实体
        1. 添加去除空格的版本
        2. 添加去除章节序号的版本
        3. 更精确的章节序号识别
        """
        expanded_list = []

        # 定义各种章节序号模式
        chapter_patterns = [
            # 第X章/第X节 类型
            r'^第[一二三四五六七八九十零〇\d]+章\s*',
            r'^第[一二三四五六七八九十零〇\d]+节\s*',

            # 中文数字序号类型
            r'^[一二三四五六七八九十零〇\d]+[、，]\s*',  # 一、二、三、
            r'^\(\s*[一二三四五六七八九十零〇\d]\s*\)\s*',  # （一）（二） （ 一）（ 二 ）
            r'^\[?[一二三四五六七八九十零〇\d]\]?\s*',  # [一] [二] 或 一 二

            # 阿拉伯数字序号类型
            r'^[\d]+[、.]\s*',  # 1. 2. 或 1、2、
            r'^[\d]+\.[\d]+[.、]?\s*',  # 1.1. 1.2.
            r'^[\d]+\.[\d]+\.[\d]+[.、]?\s*',  # 1.1.1. 1.1.2.
            r'^\(\s*[\d]+\s*\)\s*',  # (1) (2) ( 2) ( 2 )

            # 混合类型
            r'^[一二三四五六七八九十零〇\d]+\s*[、.]\s*',  # 一. 二.
        ]

        for item in original_list:
            # 添加原始元素
            expanded_list.append(item)

            # 去除所有空格的版本
            no_space_item = re.sub(r'\s+', '', item)
            if no_space_item != item:
                expanded_list.append(no_space_item)

            # 去除章节序号的版本
            cleaned_item = item
            for pattern in chapter_patterns:
                cleaned_item = re.sub(pattern, '', cleaned_item)

            # 继续尝试去除多个可能的章节序号（防止多重嵌套）
            temp_item = cleaned_item
            while True:
                prev_item = temp_item
                for pattern in chapter_patterns:
                    temp_item = re.sub(pattern, '', temp_item)
                if temp_item == prev_item:  # 没有变化，退出循环
                    break

            cleaned_item = temp_item

            # 如果去除章节序号后的内容与原内容不同，且不为空，则添加
            if cleaned_item != item and cleaned_item.strip():
                expanded_list.append(cleaned_item)

                # 添加去除所有空格的版本
                no_space_cleaned = re.sub(r'\s+', '', cleaned_item)
                if no_space_cleaned != cleaned_item:
                    expanded_list.append(no_space_cleaned)

        return expanded_list

    def expand_all_lists_in_meta_dict(self, data_dict):
        """
        对字典中所有的列表应用expand_list_advanced函数
        """
        expanded_dict = {}

        for doc_name, headers_dict in data_dict.items():
            expanded_headers_dict = {}

            for header_key, header_list in headers_dict.items():
                # 对每个列表应用元数据扩充函数
                expanded_list = self.expand_meta_data(header_list)
                expanded_headers_dict[header_key] = expanded_list

            expanded_dict[doc_name] = expanded_headers_dict

        return expanded_dict

    def get_expand_meta_dict(self):
        """
        根据上传文档产生的collection，读取其元数据列表，为了健壮性，进行元数据列表的扩写，比如 第一章前言 ->[第一章前言,前言]，
        方便后续query中的实体识别。
        Returns:
                meta_dict_expand: 扩展后的元数据列表
        """


        meta_dict = {}
        document_name_set = set([x['document_name'] for x in self.metadata_list])

        for document_name in document_name_set:
            header1_set = set()
            header2_set = set()
            header3_set = set()
            for data in self.metadata_list:
                if data['document_name'] == document_name:
                    header1_set.add(data['Header1'])
                    header2_set.add(data['Header2'])
                    header3_set.add(data['Header3'])
            meta_dict[document_name] = {'Header1': list(header1_set), 'Header2': list(header2_set),
                                        'Header3': list(header3_set)}
        print(meta_dict)
        meta_dict_expand = self.expand_all_lists_in_meta_dict(meta_dict)
        return meta_dict_expand

    def get_meta_dict(self):
        """
        根据上传文档产生的collection，读取其元数据列表，但是不进行扩写（扩写后token占用过大）
        Returns:
                meta_dict: 扩展后的元数据列表
        """


        meta_dict = {}
        document_name_set = set([x['document_name'] for x in self.metadata_list])

        for document_name in document_name_set:
            header1_set = set()
            header2_set = set()
            header3_set = set()
            for data in self.metadata_list:
                if data['document_name'] == document_name:
                    header1_set.add(data['Header1'])
                    header2_set.add(data['Header2'])
                    header3_set.add(data['Header3'])
            meta_dict[document_name] = {'Header1': list(header1_set), 'Header2': list(header2_set),
                                        'Header3': list(header3_set)}
        return meta_dict

    def search_and_filter_function(self, **search_params):
        """
        实现搜索、筛选和生成SQL查询字符串的功能

        Args:
            **search_params: 搜索参数，可以包含 document_name, Header1, Header2, Header3

        Returns:
            tuple: (筛选后的字典列表, SQL查询字符串列表)

        example：
         输入：Header1='前言' 和 Header2='评估工作'
         输出：Header2 like '%二、 评估工作的依据%' and document_name like '%府谷县田家寨镇高寒岭景区游客中心及景区配套设施项目地质灾害危险性评估%' and Header1 like '%前言%' and ids like '%463880608303830351%'
        """
        import ast

        # 将字符串转换为真正的字典
        dict_list = []
        for item in self.metadata_list:
            if isinstance(item, str):
                try:
                    # 使用ast.literal_eval安全地转换字符串为字典
                    converted_dict = ast.literal_eval(item)
                    dict_list.append(converted_dict)
                except:
                    # 如果转换失败，尝试使用eval（注意安全性）
                    converted_dict = eval(item)
                    dict_list.append(converted_dict)
            else:
                dict_list.append(item)

        # 第一步：根据搜索参数进行模糊匹配
        filtered_dicts = []
        for item in dict_list:
            match = True
            for key, value in search_params.items():
                if key in item:
                    # 使用in操作实现类似LIKE的模糊匹配
                    if value not in str(item[key]):
                        match = False
                        break
            if match:
                filtered_dicts.append(item)

        # 第二步：统计每个dict中"Unknown"的数量
        unknown_counts = []
        for item in filtered_dicts:
            count = sum(1 for v in item.values() if str(v) == "Unknown")
            unknown_counts.append(count)

        # 第三步：找出Unknown数量最多的字典
        if not unknown_counts:
            return [], []

        max_unknown_count = max(unknown_counts)
        result_dicts = []
        for i, count in enumerate(unknown_counts):
            if count == max_unknown_count:
                result_dicts.append(filtered_dicts[i])

        # 第四步：生成SQL查询字符串
        sql_strings = []
        for item in result_dicts:
            conditions = []
            for key, value in item.items():
                if key != 'ids' :  # 不包含ids字段，id不能被like，其实也可以直接用ids精确搜索，考虑sql的可读性和数据量并不大，就不改了
                    if value != 'Unknown':
                        escaped_value = str(value).replace("'", "''")  # 转义单引号
                        conditions.append(f"{key} like '%{escaped_value}%'")

            sql_string = " and ".join(conditions)
            sql_strings.append(sql_string)

        return result_dicts, sql_strings

    def retrieve_with_filter_conditions(self, filter_conditions: List[str]) -> str:
        """
        根据一组 filter条件，返回检索内容

        Returns:

        """
        ret_chunks = ""
        for filter_condition in filter_conditions:
            logger.info(f"正在执行召回条件: {filter_condition}")
            # print("query_condition: ", query_condition)
            ret = self.client.query(
                    collection_name=self.collection_name,
                    filter=f"{filter_condition}",
                    output_fields=["ids", "text"],
                    limit=500
                )
            logger.info(f"召回chunk的ids: {ret[0]['ids']}")
            if ret[0]['text'] not in ret_chunks: # 防止重复
                ret_chunks+=ret[0]['text']
        return ret_chunks

    def retrieve_with_user_qurey(self, entity_dict:Dict) -> str:
        """
            entity_dict:大模型抽取的实体字典
            由3组实体组成，references（用户要参考的实体）、continue_writing（用户想续写的实体）、rewrite_targets（用户想改写的实体）
            例如：
            {
              "references": [
                {
                  "document_name": "陕西省府谷县中汇富能矿业有限公司府谷县中汇富能煤矿BT4崩塌、BT5崩塌、H01滑坡专项调查评估报告",
                  "Header1": "第一章 评估工作概述",
                  "Header2": "",
                  "Header3": ""
                },
                {
                  "document_name": "陕西省府谷县中汇富能矿业有限公司府谷县中汇富能煤矿BT4崩塌、BT5崩塌、H01滑坡专项调查评估报告",
                  "Header1": "第二章 地质环境条件",
                  "Header2": "一、 区域地质背景",
                  "Header3": ""
                }
              ],
              "continue_writing": [],
              "rewrite_targets": [
                {
                  "document_name": "府谷县田家寨镇高寒岭景区游客中心及景区配套设施项目地质灾害危险性评估",
                  "Header1": "前言",
                  "Header2": "一、 任务由来",
                  "Header3": ""
                }
              ]
            }
        Returns:

        """
        get_txet_list = []
        # for key in ["references","continue_writing","rewrite_targets"]:
        references = entity_dict.get("references")
        continue_writing = entity_dict.get("continue_writing")
        rewrite_targets = entity_dict.get("rewrite_targets")

        if len(references) > 0:
            for item in references:
                references_result_dicts, references_sql_strings = self.search_and_filter_function(**item)
                logger.info(
                    f"\n\n============================================= 处理references部分 =============================================")
                logger.info(f"references 元数据识别结果: {references_result_dicts}")
                logger.info(f"references 查询语句列表: {references_sql_strings}")
                # 根据生成的语句执行查询，获取chunks
                ret_text = item["document_name"] + "\n" + self.retrieve_with_filter_conditions(filter_conditions=references_sql_strings)
                # 组合
                get_txet_list.append(ret_text)

        if len(continue_writing) > 0:
            for item in continue_writing:
                continue_writing_result_dicts, continue_writing_sql_strings = self.search_and_filter_function(
                    **item)
                logger.info(
                    f"\n\n============================================= 处理continue_writing部分 =============================================")
                logger.info(f"continue_writing 元数据识别结果: {continue_writing_result_dicts}")
                logger.info(f"continue_writing 查询语句列表: {continue_writing_sql_strings}")
                # 根据生成的语句执行查询，获取chunks
                ret_text = item["document_name"] + "\n" + self.retrieve_with_filter_conditions(filter_conditions=continue_writing_sql_strings)
                # 组合
                get_txet_list.append(ret_text)

        if len(rewrite_targets) > 0:
            for item in rewrite_targets:
                rewrite_targets_result_dicts, rewrite_targets_sql_strings = self.search_and_filter_function(**item)
                logger.info(
                    f"\n\n============================================= 处理rewrite_targets部分 =============================================")
                logger.info(f"rewrite_targets 元数据识别结果: {rewrite_targets_result_dicts}")
                logger.info(f"rewrite_targets 查询语句列表: {rewrite_targets_sql_strings}")
                # 根据生成的语句执行查询，获取chunks
                ret_text = item["document_name"] + "\n" + retriever.retrieve_with_filter_conditions(filter_conditions=rewrite_targets_sql_strings)
                # 组合
                get_txet_list.append(ret_text)
        ret_text_from_qurey = "\n\n".join(get_txet_list)
        return ret_text_from_qurey

from langchain_core.prompts import PromptTemplate
from config.prompts import GET_ENTITY_PROMPT
if __name__ == "__main__":
    retriever = Retriever()
    # 获取上传文档的实体字典
    entity_dict_from_all_file = retriever.get_meta_dict()
    logger.info(f"上传文档的实体字典为: {entity_dict_from_all_file}")
    user_query = """我是本项目实施方案的技术总监，需要对原撰写的实施方案《府谷县田家寨镇高寒岭景区游客中心及景区配套设施项目地质灾害危险性评估》前言中的任务由来这一小节进行修改，主要修改的原因包括两个方面，一是我们对实施的项目进行了删减和调整，删除了2025年的项目(所有项目编号为“2025-"的项目)不再纳入本实施方案，同步调整实施方案的时间为2026-2030年， 请根据《陕西省府谷县中汇富能矿业有限公司府谷县中汇富能煤矿BT4崩塌、BT5崩塌、H01滑坡专项调查评估报告》的第一章评估工作概述 和第二章地质环境条件的第一小节区域地质背景进行调整。"""

    # 填充实体抽取Agent的提示词模板
    sys_prompt = PromptTemplate.from_template(GET_ENTITY_PROMPT)
    sys_prompt = sys_prompt.format(user_query=user_query, entity_dict=entity_dict_from_all_file)
    test_agent = GetEntityAgent(prompt_format=sys_prompt)
    anwser = test_agent.agent.invoke(
            {"role": "user", "content": user_query},
        config={"configurable": {"thread_id": AGENT_CONFIG["thread_id_entity"]}},
    )
    logger.info(f"实体抽取结果: {anwser["messages"][-1].content}")
    entity_dict_from_qurey = json.loads(anwser["messages"][-1].content)
    # 根据实体抽取结果召回文档
    rag_text_from_qurey = retriever.retrieve_with_user_qurey(entity_dict=entity_dict_from_qurey)

    print(rag_text_from_qurey)

    # get_txet_list = []
    # for item in search_json:
    #     # 根据agent返回的实体抽取结果 search_json，生成查询语句
    #     result_dicts, sql_strings =retriever.search_and_filter_function(**item)
    #     logger.info(f"元数据识别结果: {result_dicts}")
    #     logger.info(f"查询语句列表: {sql_strings}")
    #     # 根据生成的语句执行查询，获取chunks
    #     ret_text = retriever.retrieve_with_qureys(sql_strings)
    #     # 组合
    #     get_txet_list.append(ret_text)


    #     print("="*100)
    #     print(ret_text)
    #     print("=" * 100)
    # print("\n".join(get_txet_list))

    # # 一段用户提问可能会产生一个含多个实体关系的json，需要解析后调用多次search_and_filter_function（）
    # result_dicts, sql_strings = retriever.search_and_filter_function(document_name="陕西省府谷县中汇富能矿业有限公司府谷县中汇富能煤矿BT4崩塌、BT5崩塌、H01滑坡专项调查评估报告",
    #                                      Header1="地质环境条件",Header2="区域地质背景"
    #                                      )
    # print("result_dicts",result_dicts)
    # print("sql_strings",sql_strings)
    # # 一次search_and_filter_function，可能返回含多个sql的列表，所以需要多次调用 milvus的query
    # retriever.retrieve_with_qurey(sql_strings)

    # ret = retriever.retrieve("我想修改《恒益煤业张城梁治理区生态环境恢复综合治理方案》的第 3.3 治理目标 小节，原因是项目内人均年纯收入的预期提高，原方案过于保守，请做出调整。以markdown格式输出。")
    # print(ret)