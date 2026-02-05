import re
import os
import logging
from pathlib import Path
from typing import List, Optional, Callable

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MarkdownCleaner:
    """
    高效清洗 Markdown 文件的工具类，适用于大规模批量处理（如 1 万+ 文件）
    """

    def __init__(self,
                 remove_page_numbers: bool = True,
                 remove_headers_footers: bool = True,
                 remove_html_tags: bool = True,
                 fix_whitespace: bool = True,
                 fix_line_breaks: bool = True,
                 clean_extra_newlines: bool = True,

                 remove_garbled_text: bool = True,
                 clean_title_level1: bool = True,
                 clean_title_level2: bool = True,
                 clean_title_level3: bool = True,
                 clean_title_level4: bool = True,
                 clean_title_level_wrong: bool = True,
                 custom_rules: Optional[List[Callable[[str], str]]] = None,

                 protect_images: bool = True,
                 protect_formulas: bool = True,
                 protect_tables: bool = True,
                 protect_codes: bool = True,
                 ):
        """
        初始化清洗规则

        Args:
            remove_page_numbers: 是否移除页码（如 "第 5 页"）
            remove_headers_footers: 是否移除页眉页脚
            remove_html_tags:是否删除html内联标签，eg。 <span id="page0"></span>
            fix_whitespace: 修复中文与中文，中文与数字，中文与英文之间的 除换行符 外的空白符
            fix_line_breaks: 是否修复 PDF 解析导致的错误换行
            clean_extra_newlines: 是否合并多余空行
            remove_references: 是否删除参考文献
            remove_garbled_text: 是否删除乱码

            clean_title_level1: 是否清洗一级标题
            clean_title_level2: 是否清洗二级标题
            clean_title_level3: 是否清洗三级标题
            clean_title_level4: 是否清洗四级标题
            clean_title_level_wrong: 是否清洗错误标题
            custom_rules: 自定义清洗函数列表 [func(text) -> text]

        初始化保护规则
            protect_images：清洗时是否保护图片（默认不保护，图片一般会导致文字分割，语义断层）
            protect_formulas:清洗时是否保护公式
            protect_tables:清洗时是否保护表格
            protect_codes:清洗时是否保护代码

        """
        self.remove_page_numbers = remove_page_numbers
        self.remove_headers_footers = remove_headers_footers
        self.remove_html_tags = remove_html_tags
        self.fix_whitespace = fix_whitespace
        self.fix_line_breaks = fix_line_breaks
        self.clean_extra_newlines = clean_extra_newlines

        self.remove_garbled_text = remove_garbled_text
        self.clean_title_level1 = clean_title_level1
        self.clean_title_level2 = clean_title_level2
        self.clean_title_level3 = clean_title_level3
        self.clean_title_level4 = clean_title_level4
        self.clean_title_level_wrong = clean_title_level_wrong
        self.custom_rules = custom_rules or []

        self.protect_images = protect_images
        self.protect_formulas = protect_formulas
        self.protect_tables = protect_tables
        self.protect_codes = protect_codes

        # 预编译正则（提升性能）
        self._compile_patterns()

    def _compile_patterns(self):
        print(f"MarkdownCleaner类 | 预编译选择的正则表达式\n")
        """预编译所有正则表达式，避免重复解析"""
        if self.remove_page_numbers:
            # 匹配：第 5 页, Page 5, - 5 -, etc.
            self.page_pattern = re.compile(
                r'(?:第\s*\d+\s*页|Page\s*\d+|\s*-\s*\d+\s*-\s*)',
                re.IGNORECASE
            )

        if self.remove_headers_footers:
            # 匹配：© 2024 Company, CONFIDENTIAL, DRAFT 等
            self.header_footer_pattern = re.compile(
                r'(?:©\s*\d{4}.*|CONFIDENTIAL|DRAFT|INTERNAL USE ONLY)',
                re.IGNORECASE
            )

        if self.remove_html_tags:
            self.html_tag_pattern = re.compile(r'<span.*></span>|\(#page.*?\)')

        if self.fix_whitespace:
            """
            该试验规律与陈 新等的类似成果基本 2.0 3.0一致 。
            需要说明的是 text text2

            ->

            该试验规律与陈新等的类似成果基本2.0 3.0一致。
            需要说明的是text text2
            """
            # all_punct = r'，。！？；：""''（）【】《》〈〉‘’“”、·…—–\u3000!@#$%^&*()_+=\[\]{}|\\;:\'"<>,./?`~\-'
            # self.whitespace_pattern = re.compile(rf'([\u4e00-\u9fa5])(?:[ \t\r\u00a0\u3000]+)([\u4e00-\u9fa50-9a-zA-Z{all_punct}])')
            self.whitespace_pattern = re.compile(
                rf'([\u4e00-\u9fa5])(?:[ \t\r\u00a0\u3000]+)([\u4e00-\u9fa50-9a-zA-Z，。！？；：""''（）【】《》〈〉‘’“”、·…—–\u3000!@#$%^&*()_+=\[\]{}|\\;:\'"<>,./?`~\-])')

        if self.fix_line_breaks:
            # 修复普通段落中的换行，但保留标题/列表
            """
            eg1.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            # 这是一个标题

            eg2.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            1.这是一个标题
            """
            self.line_break_pattern = re.compile(
                r'([^\n])\n(?!\s*([-#*+]|\d+\.))'
            )  # 匹配：非换行符+换行符（且后续不能出现 空格+【-#*+ 或 至少1个数字+.】）,，注意不能写成[#-*+]，会被识别成 #’到‘*的所有字符，应该写成[-#*+]

        if self.clean_extra_newlines:
            self.extra_newline_pattern = re.compile(r'\n{3,}')

        if self.remove_garbled_text:
            self.garbled_text_pattern = re.compile(r'[\uF000-\uF0FF]')

        if self.clean_title_level1:
            # eg1. ## 中文/英文 -> # 中文/英文
            self.title_level1_pattern = re.compile(r'^#+\s*(?P<text>[\u4e00-\u9fff a-zA-Z])', flags=re.MULTILINE)

        if self.clean_title_level2:
            # eg1. # 1 中文/英文 -> ## 1 中文/英文 ；eg2. ### 1. 中文/英文 -> ## 1. 中文/英文 \*{0,3}是匹配英文斜体
            self.title_level2_pattern = re.compile(r'^#+\s*(\d|\*{0,3}\d\.)\s*(?P<text>[\u4e00-\u9fff a-zA-Z])',
                                                   flags=re.MULTILINE)

        if self.clean_title_level3:
            # eg1. # 1.1 中文/英文 -> ### 1.1 中文/英文 ；eg2. # 1.1. 中文/英文-> ### 1.1. 中文/英文
            self.title_level3_pattern = re.compile(
                r'^#+\s*(\*{0,3}\d)\.\s*(\d|\d\.)\s*(?P<text>[\u4e00-\u9fff a-zA-Z])',
                flags=re.MULTILINE)

        if self.clean_title_level4:
            # eg1. # 1.1.1 中文/英文 -> ### 1.1.1 中文/英文 ； eg2. # 1.1.1. 中文/英文-> ### 1.1.1. 中文/英文
            self.title_level4_pattern = re.compile(
                r'^#+\s*(\*{0,3}\d)\.\s*(\d|\d\.)\.\s*(\d|\d\.)\s*(?P<text>[\u4e00-\u9fff a-zA-Z])', flags=re.MULTILINE)
        if self.clean_title_level_wrong:
            # eg1. #### (2)*α*=60° -> (2)*α*=60°
            self.title_level_wrong_pattern = re.compile(r'^#+\s*([(（]|表{\d}|table{\d})', flags=re.MULTILINE)

        # 预编译清洗规则
        # self.protect_images_pattern = re.compile(r'!\[.*?\]\(.*?\)')
        # 图片及其注释的4种形式
        self.protect_images_zh_pattern = re.compile(r'!\[.*?\]\(.*?\)\n+图\d+.*?\n+Fig\.{0,1}\s*\d+.*')
        self.protect_images_zh2_pattern = re.compile(r'!\[.*?\]\(.*?\)\s*\n+图\d+\s*.*Fig\.{0,1}\d+.*')
        self.protect_images_zh3_pattern = re.compile(r'!\[.*?\]\(.*?\)\s*\n+图\d+\s*.*\s*\n+Fig\.{0,1}\d+.*')
        self.protect_images_en1_pattern = re.compile(r'!\[.*?\]\(.*?\)\n+Fig\.{0,1}\s*\d+.*')
        self.protect_images_en2_pattern = re.compile(r'!\[.*?\]\(.*?\)\n+[\*]+Fig\.{0,1}\s*\d+.*')
        self.protect_images_en3_pattern = re.compile(r'!\[.*?\]\(.*?\)\n+[\*]+Figure\.{0,1}\s*\d+.*')

        # 中文文章图片及其中文、英文注释的纯删除操作(必须按顺序执行)
        self.delete_images_zh1_pattern = re.compile(r'!\[.*?\].*\n+\([abcd]\).*\n')
        self.delete_images_zh2_pattern = re.compile(r'!\[.*?\].*\n+图.*\n+Fig.*\n')
        self.delete_images_zh3_pattern = re.compile(r'!\[.*?\].*\n+图.*\n')
        self.delete_images_zh4_pattern = re.compile(r'!\[.*?\].*\n+.*Fig.*\n')
        self.delete_images_zh5_pattern = re.compile(r'\n.*Fig.*\n|\n.*图.*\n')

        self.delete_images_en1_pattern = re.compile(r'!\[.*?\].*?\n+Fig.*\n')
        self.delete_images_en2_pattern = re.compile(r'!\[.*?\].*?\n+[\*]+Fig.*\n')

        self.protect_formulas_pattern = re.compile(r"\$\$?.*?\$\$?")
        self.protect_codes_pattern = re.compile(r"`[^`]*`")
        self.protect_tables_pattern = re.compile(r'^\|.*\|\s*$(?:\n^\|[-|:\s]*\|\s*$)+(?:\n^\|.*\|\s*$)*',
                                                 flags=re.MULTILINE)

    def _detect_language(self, text: str) -> str:
        """
        简单语言检测：基于中文字符比例
        Returns:
            'zh' for Chinese, 'en' for English (or others)
        """
        if not text:
            return "unknown"

        # 统计中文字符（Unicode 范围：\u4e00-\u9fff）
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
        total_chars = len(re.findall(r'[a-zA-Z\u4e00-\u9fff]', text))  # 只统计中英文字符

        if total_chars == 0:
            return "unknown"

        chinese_ratio = len(chinese_chars) / total_chars
        return "zh" if chinese_ratio > 0.3 else "en"

    def protect_contents(self, text: str, placeholders: list) -> tuple[str, list[str]]:

        language = self._detect_language(text)

        # 保护 LaTeX 公式 $...$ 或 $$...$$
        def protect_formula(match):
            placeholders.append(match.group(0))
            return f"__FORMULA_{len(placeholders) - 1}__"

        # 保护行内代码 `...`
        def protect_code(match):
            placeholders.append(match.group(0))
            return f"__CODE_{len(placeholders) - 1}__"

        # 保护表格（Markdown 表格格式）
        def protect_table(match):
            placeholders.append(match.group(0))
            return f"__TABLE_{len(placeholders) - 1}__"

        # 保护图片 ![alt text](url)
        def protect_image(match):
            placeholders.append(match.group(0))
            return f"__IMAGE_{len(placeholders) - 1}__"

        if self.protect_formulas:
            text = self.protect_formulas_pattern.sub(protect_formula, text)
        else:
            text = re.sub(r"\$?.*?\$?", '', text)

        if self.protect_codes:
            text = self.protect_codes_pattern.sub(protect_code, text)
        else:
            text = re.sub(r"`[^`]*`", '', text)

        if self.protect_tables:
            text = self.protect_tables_pattern.sub(protect_table, text)
        else:
            text = re.sub(r'^\|.*\|\s*$(?:\n^\|[-|:\s]*\|\s*$)+(?:\n^\|.*\|\s*$)*', '', text)

        if self.protect_images:
            text = self.protect_images_zh_pattern.sub(protect_image, text)
            text = self.protect_images_zh2_pattern.sub(protect_image, text)
            text = self.protect_images_zh3_pattern.sub(protect_image, text)
            text = self.protect_images_en1_pattern.sub(protect_image, text)
            text = self.protect_images_en2_pattern.sub(protect_image, text)
            text = self.protect_images_en3_pattern.sub(protect_image, text)
        elif language == 'zh':
            text = self.delete_images_zh1_pattern.sub('', text)  # 模式一为了删除 大图中的子图，需多几次
            text = self.delete_images_zh1_pattern.sub('', text)
            text = self.delete_images_zh1_pattern.sub('', text)

            text = self.delete_images_zh2_pattern.sub('', text)
            text = self.delete_images_zh3_pattern.sub('', text)
            text = self.delete_images_zh4_pattern.sub('', text)
            text = self.delete_images_zh5_pattern.sub('', text)
        elif language == 'en':
            text = self.delete_images_en1_pattern.sub('', text)
            text = self.delete_images_en2_pattern.sub('', text)

        return text, placeholders

    def clean_text(self, text: str) -> str:
        """
        清洗单段 Markdown 文本

        Args:
            text: 原始 Markdown 文本

        Returns:
            清洗后的 Markdown 文本
        """
        cleaned = text
        # 1. 临时保护公式、代码块、表格和图片（替换为占位符）
        placeholders = []

        cleaned, placeholders = self.protect_contents(text=cleaned, placeholders=placeholders)

        # 1. 移除页码
        if self.remove_page_numbers:
            cleaned = self.page_pattern.sub('', cleaned)

        # 2. 移除页眉页脚
        if self.remove_headers_footers:
            cleaned = self.header_footer_pattern.sub('', cleaned)

        if self.remove_html_tags:
            cleaned = self.html_tag_pattern.sub('', cleaned)

        # 修复无意义的字间空白
        if self.fix_whitespace:
            cleaned = self.whitespace_pattern.sub(r'\1\2', cleaned)

        # 3. 修复断行
        if self.fix_line_breaks:
            cleaned = self.line_break_pattern.sub(r'\1 ', cleaned)

        # 清洗标题层级
        if self.clean_title_level1:
            cleaned = self.title_level1_pattern.sub(r'# \g<text>', cleaned)
        if self.clean_title_level2:
            cleaned = self.title_level2_pattern.sub(r'## \1 \g<text>', cleaned)
        if self.clean_title_level3:
            cleaned = self.title_level3_pattern.sub(r'### \1.\2 \g<text>', cleaned)
        if self.clean_title_level4:
            cleaned = self.title_level4_pattern.sub(r'### \1.\2.\3 \g<text>', cleaned)
        if self.clean_title_level_wrong:
            cleaned = self.title_level_wrong_pattern.sub(r'\1', cleaned)
        # 5. 合并多余空行
        if self.clean_extra_newlines:
            cleaned = self.extra_newline_pattern.sub('\n\n', cleaned)

        # 删除乱码
        if self.remove_garbled_text:
            cleaned = self.garbled_text_pattern.sub('', cleaned)

        cleaned = '\n'.join(line.rstrip() for line in cleaned.splitlines())  # 去除每行行末的空白符
        cleaned = re.sub(r'\n+', '\n', cleaned)  # 文字间不留换行

        # 应用自定义规则
        for rule in self.custom_rules:
            cleaned = rule(cleaned)

        # 恢复公式、代码、表格和图片
        for i, ph in enumerate(placeholders):
            if ph.startswith("$") and self.protect_formulas:
                cleaned = cleaned.replace(f"__FORMULA_{i}__", ph)
            elif ph.startswith("`") and self.protect_codes:
                cleaned = cleaned.replace(f"__CODE_{i}__", ph)
            elif ph.startswith("|") and self.protect_tables:
                cleaned = cleaned.replace(f"__TABLE_{i}__", f"\n{ph}\n")
            elif ph.startswith("![") and self.protect_images:
                cleaned = cleaned.replace(f"__IMAGE_{i}__", f"\n{ph}\n")

        return cleaned.strip()

    def clean_file(self, input_path: str, output_path: str) -> bool:
        """
        清洗单个 Markdown 文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径

        Returns:
            bool: 是否成功
        """
        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                content = f.read()

            cleaned_content = self.clean_text(content)

            out_path = output_path or input_path
            os.makedirs(os.path.dirname(out_path), exist_ok=True)  # 创建文件（output_path）的目录部分，如果已存在不报错
            with open(out_path, 'w', encoding='utf-8') as f:  # 覆写
                f.write(cleaned_content)

            return True
        except Exception as e:
            logger.error(f"清洗文件失败 {input_path}: {e}")
            return False

    def clean_batch(self,
                    input_dir: str,
                    output_dir: Optional[str] = None,
                    file_ext: str = ".md",
                    max_workers: int = 4) -> dict:
        """
        批量清洗目录下所有 Markdown 文件（可扩展为多进程）

        Args:
            input_dir: 输入目录
            output_dir: 输出目录（None 表示覆盖原文件）
            file_ext: 文件扩展名
            max_workers: 并发数（当前为单线程，可扩展）

        Returns:
            dict: 统计结果 {'total': int, 'success': int, 'failed': int}
        """
        input_path = Path(input_dir)
        markdown_files = list(input_path.rglob(f"*{file_ext}"))

        stats = {"total": len(markdown_files), "success": 0, "failed": 0}

        for md_file in markdown_files:
            rel_path = md_file.relative_to(input_path)
            out_file = Path(output_dir) / rel_path if output_dir else md_file

            if self.clean_file(str(md_file), str(out_file)):
                stats["success"] += 1
            else:
                stats["failed"] += 1

            if stats["total"] > 100 and stats["success"] % 100 == 0:
                logger.info(f"已处理 {stats['success']} / {stats['total']} 文件")

        logger.info(f"批量清洗完成: {stats}")
        return stats


class AcademicMarkdownCleaner(MarkdownCleaner):
    def __init__(self,
                 remove_references: bool = True,
                 fix_line_breaks: bool = True,
                 citation_superscript: bool = True,
                 remove_above_title: bool = True,
                 clean_content_between_titles_and_abstract: bool = True,
                 **kwargs,
                 ):
        self.remove_above_title = remove_above_title  # 移除文章标题以前的内容（保留正文内容）
        self.remove_references = remove_references
        self.fix_line_breaks = fix_line_breaks
        self.remove_citation_superscript = citation_superscript  # 移除文中的角标和引用标识 ，【注意搭配对公式的保护代码使用】
        self.clean_content_between_titles_and_abstract = clean_content_between_titles_and_abstract  # 清除 标题和摘要之间的信息（通常是作者、期刊等信息）
        super().__init__(**kwargs)  # 初始化父类

        # 预编译学术类正则
        self._acdemic_complile_patterns()

    def _acdemic_complile_patterns(self):
        print(f"AcademicMarkdownCleaner类 | 预编译选择的正则表达式\n")
        """预编译所有正则表达式，避免重复解析"""

        if self.fix_line_breaks:
            # 修复普通段落中的换行，但保留标题/列表
            """
            eg1.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            # 这是一个标题

            eg2.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            1.这是一个标题
            """
            self.line_break_pattern = re.compile(
                r'([^\n])\n(?!\s*([-#*+]|\d+\.|摘\s{0,1}要|关键词|key\s{0,2}words|中图分类号|文献标志码|文章编号|收稿日期|修订日期|基金项目|作者简介|通信作者))'
                , flags=re.IGNORECASE
            )  # 匹配：非换行符+换行符（且后续不能出现 空格+【-#*+ 或 至少1个数字+.】）,，注意不能写成[#-*+]，会被识别成 #’到‘*的所有字符，应该写成[-#*+]

        if self.remove_references:
            self.reference_pattern = re.compile(
                r'(?:^|\n)(?:[-*#\s]*)?(?:References?|\*{0,2}References?\*{0,2}|参考\s{0,3}文献|参考文献\*{0,2}\(References?\)\*{0,2}|Bibliography|Works Cited)[^a-zA-Z\u4e00-\u9fa5]*[\s\S]*$',
                flags=re.IGNORECASE | re.MULTILINE)

        if self.remove_citation_superscript:
            self.citation_pattern = re.compile(r'<sup>.{1,15}</sup>\s?|\[.{1,15}]')

        if self.remove_above_title:
            self.above_title_pattern = re.compile(r'^[^#]*')

        if self.clean_content_between_titles_and_abstract:
            # self.content_between_title_and_abstract_pattern_zh = re.compile(r'(# .*)\n+.*\n+(#{0,2}\s*\*{0,2}摘\s{0,1}要.*)\n*')
            # self.content_between_title_and_abstract_pattern_en = re.compile(r'(# [\*a-zA-Z ]+).*?(#*\s*[\*]*Abstract)', flags=re.DOTALL)
            pass

    def clean_text(self, text: str) -> str:
        """
        清洗单段 Markdown 文本

        Args:
            text: 原始 Markdown 文本

        Returns:
            清洗后的 Markdown 文本
        """
        cleaned = text
        # 1. 临时保护公式、代码块、表格和图片（替换为占位符）
        placeholders = []

        cleaned, placeholders = self.protect_contents(text=cleaned, placeholders=placeholders)

        # 1. 移除页码
        if self.remove_page_numbers:
            cleaned = self.page_pattern.sub('', cleaned)

        # 2. 移除页眉页脚
        if self.remove_headers_footers:
            cleaned = self.header_footer_pattern.sub('', cleaned)

        # 移除文章标题前的内同
        if self.remove_above_title:
            cleaned = self.above_title_pattern.sub('', cleaned)

        # 修复无意义的字间空白
        if self.fix_whitespace:
            cleaned = self.whitespace_pattern.sub(r'\1\2', cleaned)

        # 3. 修复断行
        if self.fix_line_breaks:
            cleaned = self.line_break_pattern.sub(r'\1 ', cleaned)  # 需要在保护代码前后增加换行保证结构不被破坏
        #
        if self.remove_references:
            cleaned = self.reference_pattern.sub('', cleaned)

        # 清除引用角标和引用符[1]
        if self.remove_citation_superscript:
            cleaned = self.citation_pattern.sub('', cleaned)

        # 清洗标题层级
        if self.clean_title_level1:
            cleaned = self.title_level1_pattern.sub(r'# \g<text>', cleaned)
        if self.clean_title_level2:
            cleaned = self.title_level2_pattern.sub(r'## \1 \g<text>', cleaned)
        if self.clean_title_level3:
            cleaned = self.title_level3_pattern.sub(r'### \1.\2 \g<text>', cleaned)
        if self.clean_title_level4:
            cleaned = self.title_level4_pattern.sub(r'### \1.\2.\3 \g<text>', cleaned)
        if self.clean_title_level_wrong:
            cleaned = self.title_level_wrong_pattern.sub(r'\1', cleaned)

        cleaned = re.sub(r'^(?:中图分类号|文献标识码|文章编号|收稿日期|基金项目|作者简介|通信作者).*?\n', r'', cleaned,
                         flags=re.MULTILINE)

        # 5. 合并多余空行
        if self.clean_extra_newlines:
            cleaned = self.extra_newline_pattern.sub('\n\n', cleaned)

        # 删除乱码
        if self.remove_garbled_text:
            cleaned = self.garbled_text_pattern.sub('', cleaned)

        if self.clean_content_between_titles_and_abstract:
            # cleaned = self.content_between_title_and_abstract_pattern_zh.sub('\1\n\2', cleaned) # 一编译输出就有乱码
            # cleaned = self.content_between_title_and_abstract_pattern_en.sub('\1\n\2', cleaned)
            cleaned = re.sub(r'(# [\*\u4e00-\u9fffA-Za-z –-]+).*?(#{0,2}\s*\*{0,2}摘\s{0,1}要)', r'\1\n\2', cleaned,
                             flags=re.DOTALL)
            cleaned = re.sub(r'(# [\*a-zA-Z –-]+).*?(#*\s*[\*]*Abstract)', r'\1\n\2', cleaned, flags=re.DOTALL)

        cleaned = re.sub(r'\n\n', '\n', cleaned)  # 最后再清除多余的换行

        # 应用自定义规则
        for rule in self.custom_rules:
            cleaned = rule(cleaned)

        # 恢复公式、代码、表格和图片
        for i, ph in enumerate(placeholders):
            if ph.startswith("$"):
                cleaned = cleaned.replace(f"__FORMULA_{i}__", ph)
            elif ph.startswith("`"):
                cleaned = cleaned.replace(f"__CODE_{i}__", ph)
            elif ph.startswith("|"):
                cleaned = cleaned.replace(f"__TABLE_{i}__", f"\n{ph}\n")
            elif ph.startswith("!["):
                cleaned = cleaned.replace(f"__IMAGE_{i}__", f"\n{ph}\n")

        return cleaned.strip()

class DsMarkdownCleaner(MarkdownCleaner):
    def __init__(self,
                 fix_line_breaks: bool = False,
                 fix_whitespace: bool = False,
                 remove_garbled_text: bool = True,
                 clean_title_level1: bool = True,
                 clean_title_level2: bool = True,
                 clean_title_level3: bool = True,
                 ):
        super().__init__()  # 初始化父类
        self.fix_line_breaks = fix_line_breaks
        self.fix_whitespace = fix_whitespace
        self.remove_garbled_text = remove_garbled_text
        self.clean_title_level1 = clean_title_level1
        self.clean_title_level2 = clean_title_level2
        self.clean_title_level3 = clean_title_level3
        # 预编译正则
        self._ds_complile_patterns()

    def _ds_complile_patterns(self):
        if self.fix_whitespace:
            """
            该试验规律与陈 新等的类似成果基本 2.0 3.0一致 。
            需要说明的是 text text2

            ->

            该试验规律与陈新等的类似成果基本2.0 3.0一致。
            需要说明的是text text2
            """
            # all_punct = r'，。！？；：""''（）【】《》〈〉‘’“”、·…—–\u3000!@#$%^&*()_+=\[\]{}|\\;:\'"<>,./?`~\-'
            # self.whitespace_pattern = re.compile(rf'([\u4e00-\u9fa5])(?:[ \t\r\u00a0\u3000]+)([\u4e00-\u9fa50-9a-zA-Z{all_punct}])')
            self.whitespace_pattern = re.compile(
                rf'([\u4e00-\u9fa5])(?:[ \t\r\u00a0\u3000]+)([\u4e00-\u9fa50-9a-zA-Z，。！？；：""''（）【】《》〈〉‘’“”、·…—–\u3000!@#$%^&*()_+=\[\]{}|\\;:\'"<>,./?`~\-])')

        if self.fix_line_breaks:
            # 修复普通段落中的换行，但保留标题/列表
            """
            eg1.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            # 这是一个标题

            eg2.
            这是第一段文字，但由于 PDF
            排版原因被强制换行了。
            1.这是一个标题
            """
            self.line_break_pattern = re.compile(
                r'([^\n])\n(?!\s*([-#*+]|\d+\.))'
            )  # 匹配：非换行符+换行符（且后续不能出现 空格+【-#*+ 或 至少1个数字+.】）,，注意不能写成[#-*+]，会被识别成 #’到‘*的所有字符，应该写成[-#*+]

        if self.remove_garbled_text:
            self.garbled_text_pattern = re.compile(r'[\uF000-\uF0FF]')

        if self.clean_title_level1:
            self.title_level1_pattern = re.compile(r'^#+\s*(目\s*录|前\s*言|1\.{0,1}\s{0,2}前\s*言|第\s*[一二三四五六七八九十百0-9]+\s*章|\d\.{0,1}\s{0,1}[\u4e00-\u9fff]+|委托书)', flags=re.MULTILINE)

        if self.clean_title_level2:
            self.title_level2_pattern = re.compile(
                                        r'(?!.*(?:目\s*录|前\s*言|1\s{0,2}前\s*言|第\s*[一二三四五六七八九十百0-9]+\s*章))' # 负向断言，先排除一级标题的模式，再处理二级
                                        r'^#+\s*([一二三四五六七八九十百、]+|\d\.\d\.*)\s*(?P<text>[\u4e00-\u9fff a-zA-Z])'
                                        ,flags=re.MULTILINE)

        if self.clean_title_level3:
            self.title_level3_pattern = re.compile(
                r'^#+\s*(\d+\.\d+\.\d+\.*)\s*(?P<text>[\u4e00-\u9fff a-zA-Z])',
                flags=re.MULTILINE)
            self.title_level3_pattern_add = re.compile(
                r'^#+\s*([(（）)一二三四五六七八九十百])\s*(?P<text>[\u4e00-\u9fff a-zA-Z])',
                flags=re.MULTILINE)

        self.replace_extra_hash = re.compile(r'#')  # 清洗完成后，先去除多余的#号
        self.replace_replace_hash = re.compile(r'<replace>')  # 将清洗时预留的占位符<replace>替换回#


    def clean_text(self, text: str) -> str:
        """
        清洗单段 Markdown 文本

        Args:
            text: 原始 Markdown 文本

        Returns:
            清洗后的 Markdown 文本
        """
        cleaned = text
        # 1. 临时保护公式、代码块、表格和图片（替换为占位符）
        placeholders = []
        cleaned, placeholders = self.protect_contents(text=cleaned, placeholders=placeholders)

        # 修复无意义的字间空白
        if self.fix_whitespace:
            cleaned = self.whitespace_pattern.sub(r'\1\2', cleaned)

        # 3. 修复断行
        if self.fix_line_breaks:
            cleaned = self.line_break_pattern.sub(r'\1 ', cleaned)  # 需要在保护代码前后增加换行保证结构不被破坏

        # 清洗标题层级
        if self.clean_title_level1:
            cleaned = self.title_level1_pattern.sub(r'<replace> \1', cleaned)
        if self.clean_title_level2:
            cleaned = self.title_level2_pattern.sub(r'<replace><replace> \1 \g<text>', cleaned)
        if self.clean_title_level3:
            cleaned = self.title_level3_pattern.sub(r'<replace><replace><replace> \1 \g<text>', cleaned)
            cleaned = self.title_level3_pattern_add.sub(r'<replace><replace><replace> \1 \g<text>', cleaned)

        # 清洗后去除所有多余的#，再将正确的<replace>替换为正确的#
        cleaned = self.replace_extra_hash.sub(r'', cleaned)
        cleaned = self.replace_replace_hash.sub(r'#', cleaned)

        # 恢复公式、代码、表格和图片
        for i, ph in enumerate(placeholders):
            if ph.startswith("$") and self.protect_formulas:
                cleaned = cleaned.replace(f"__FORMULA_{i}__", ph)
            elif ph.startswith("`") and self.protect_codes:
                cleaned = cleaned.replace(f"__CODE_{i}__", ph)
            elif ph.startswith("|") and self.protect_tables:
                cleaned = cleaned.replace(f"__TABLE_{i}__", f"\n{ph}\n")
            elif ph.startswith("![") and self.protect_images:
                cleaned = cleaned.replace(f"__IMAGE_{i}__", f"\n{ph}\n")

        return cleaned.strip()


# ===== 使用示例 =====
if __name__ == "__main__":
    # 1. 创建清洗器（启用所有默认规则）
    cleaner = DsMarkdownCleaner()

    # 2. 清洗单个文件
    # cleaner.clean_file("D:\唐之刚\pythonProj\chatindex\data\data_20260202\sample.md", "output/sample_clean.md")

    # 3. 批量清洗整个目录
    stats = cleaner.clean_batch(
        input_dir="/data/data_20260202\marker",
        output_dir="/data/data_20260202\clean",
        file_ext=".md",
    )


    # # 4. 自定义规则示例：移除特定水印
    # def remove_watermark(text: str) -> str:
    #     return re.sub(r'\[WATERMARK:.*?\]', '', text)
    #
    #
    # custom_cleaner = MarkdownCleaner(
    #     custom_rules=[remove_watermark]
    # )