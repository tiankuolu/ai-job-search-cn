import re
import unicodedata

from lxml import etree, html

from .rendering import PROJECT_ARTICLES, PROJECT_STACK, PROJECT_TITLE, SKILLS_LIST, one
from .resume_matcher.text_match import keyword_in_text, normalize_skill_key


def project_facts(name: str, facts: dict[str, str]) -> dict[str, str]:
    def name_key(value: str) -> str:
        return "".join(char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum())

    key = name_key(name)
    exact, aliases, partial = set(), set(), set()
    for identifier, source in facts.items():
        heading = next((line[2:].strip() for line in source.splitlines() if line.startswith("# ")), "")
        candidate = name_key(heading)
        prefix = identifier.partition("-")[0]
        if key and key == candidate:
            exact.add(prefix)
        elif key and key == name_key(unicodedata.normalize("NFKC", heading).partition("|")[0]):
            aliases.add(prefix)
        elif len(key) >= 4 and len(candidate) >= 4 and (key in candidate or candidate in key):
            partial.add(prefix)
    matches = exact or aliases or partial
    if len(matches) != 1:
        return {}
    prefix = matches.pop() + "-"
    return {identifier: source for identifier, source in facts.items() if identifier.startswith(prefix)}


def keyword_placements(sheet, facts: dict[str, str], keywords: list[str], reviews: dict) -> list[dict]:
    projects = []
    skill_items = sheet.xpath(SKILLS_LIST + '/li')
    for index, article in enumerate(sheet.xpath(PROJECT_ARTICLES)):
        titles = article.xpath(PROJECT_TITLE)
        if len(titles) == 1:
            name = titles[0].text_content().strip()
            projects.append((index, name, project_facts(name, facts)))
    result = []
    for word in keywords:
        if reviews.get(word, {}).get("experience") is not True:
            continue
        options = []
        for index, name, sources in projects:
            ids = [identifier for identifier, source in sources.items() if keyword_in_text(word, source)]
            if ids:
                options.append({"target": f"project:{index}", "label": name, "facts": ids})
        category, _ = skill_category(word, skill_items)
        options.append({"target": "skills", "label": f"专业技能 · {category}", "facts": []})
        result.append({"keyword": word, "suggested": options[0]["target"], "options": options})
    return result


SKILL_GROUPS = (
    (r"ragas|evaluation|pytest|评测|测试|回归|LangSmith|OpenTelemetry|任务完成度|对比分析", "评测与验证", r"评测|测试|验证|观测"),
    (r"rerank|\brag\b|bm25|bge|embedding|重排|检索", "RAG 检索与重排", r"RAG|检索|重排"),
    (r"\b(?:lora|qlora|sft|dpo)\b|模型训练|微调", "模型训练与微调", r"训练|微调|重排"),
    (r"agent|tool.call|\bmcp\b|langgraph|langchain|记忆", "Agent 应用开发", r"Agent|智能体|工具调用|编排"),
    (r"docker|linux|\bgit\b|kubernetes|\bk8s\b|ci/cd|部署", "工程部署", r"部署|运维|基础设施"),
    (r"react|vite|typescript|vue|前端", "前端开发", r"前端|全栈"),
    (r"fastapi|redis|sqlite|mysql|postgres|后端|数据库|rest", "后端开发", r"后端|数据库|服务开发|全栈"),
    (r"ollama|llama\.cpp|pytorch|推理|量化|transformers", "模型推理与部署", r"模型推理|推理部署|模型部署|模型工程"),
)


def skill_category(keyword: str, items) -> tuple[str, html.HtmlElement | None]:
    category, aliases = next(((name, labels) for pattern, name, labels in SKILL_GROUPS
                              if re.search(pattern, keyword, re.I)),
                             ("LLM 应用工程", r"LLM|大模型|应用工程|工程实践"))
    for item in items:
        match = re.match(r"\s*([^：:\n]+)[：:]", item.text_content())
        if match and match[1].strip() != "补充技能" and re.search(aliases, match[1], re.I):
            return match[1].strip(), item
    return category, None


def apply_keyword_placements(sheet, placements: dict[str, str]):
    articles = sheet.xpath(PROJECT_ARTICLES)
    for keyword, target in placements.items():
        if target == "skills":
            skills = one(sheet, SKILLS_LIST)
            category, group = skill_category(keyword, skills.xpath("./li"))
            if group is None:
                group = html.Element("li")
                etree.SubElement(group, "strong").text = category + "："
                skills.append(group)
            append_text(group, ("" if group.text_content().rstrip().endswith(("：", ":")) else "；") + keyword)
        else:
            index = int(target.split(":", 1)[1])
            article = articles[index]
            rows = article.xpath(PROJECT_STACK)
            if len(rows) > 1:
                raise ValueError("项目包含多个技术栈行，请先在预览中核对")
            if rows:
                row = rows[0]
            else:
                row = html.Element("p", {"class": "project-tech-stack"})
                etree.SubElement(row, "strong").text = "技术栈："
                article.append(row)
            append_text(row, ("" if row.text_content().endswith("：") else " / ") + keyword)


def append_text(element, text: str):
    if len(element):
        last = element[-1]
        last.tail = (last.tail or "") + text
    else:
        element.text = (element.text or "") + text


def resume_stack_candidates(source: str) -> list[str]:
    section = re.search(r"(?m)^## 简历技术栈[ \t]*\r?\n(?:[ \t]*\r?\n)*([^#\r\n][^\r\n]*)", source)
    if not section:
        return []
    return [term.strip() for term in section[1].split("、") if term.strip()]


def verified_stack(terms: list[str], sources: dict[str, str], job: str) -> tuple[list[str], list[str]]:
    # 项目档案的导语会附在每条编号事实之前，读取其中的同一份技术栈即可。
    source = next(iter(sources.values()), "")
    candidates = {normalize_skill_key(term): term for term in resume_stack_candidates(source)}
    keys = dict.fromkeys(normalize_skill_key(term) for term in terms)
    ordered = sorted((candidates[key] for key in keys if key in candidates),
                     key=lambda term: not keyword_in_text(term, job))
    return ordered, list(sources) if ordered else []
