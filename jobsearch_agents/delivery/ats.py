"""Score the visible ASu résumé using Resume Matcher scoring rules."""

import re
import unicodedata

from .editing import resume_document
from .resume_matcher.ats import WEIGHTS, compute_ats_score
from .resume_matcher.text_match import keyword_in_text, normalize_skill_key

RULESET = "resume-matcher-959e4587-zh-v1"


def normalized(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip()


def terms(values: list[str], jd_text: str) -> list[str]:
    retained = {}
    for value in values:
        value = normalized(value)
        if keyword_in_text(value, jd_text):
            retained.setdefault(normalize_skill_key(value), value)
    return list(retained.values())


def visible_resume(source: str) -> tuple[dict, list[dict]]:
    _, sheet = resume_document(source)
    for element in sheet.xpath(".//*[@hidden or @aria-hidden='true' or @style]"):
        style = re.sub(r"\s+", "", element.get("style", "").lower())
        if "hidden" in element.attrib or element.get("aria-hidden") == "true" or re.search(r"(?:^|;)(?:display:none|visibility:hidden)", style):
            element.drop_tree()
    header = sheet.find("header")
    headline = ""
    contact = False
    if header is not None:
        header_text = header.text_content()
        match = re.search(r"求职(?:意向|目标)[：:]\s*([^\n]+)", header_text)
        headline = normalized(match[1]) if match else ""
        contact = bool(header.xpath(".//a[starts-with(@href, 'mailto:')]")
                       or re.search(r"(?<!\d)1\d{10}(?!\d)", header_text))
    sections = []
    for section in sheet.xpath("./section"):
        labels = section.xpath("./h2")
        if not labels:
            continue
        label = normalized(labels[0].text_content())
        # Adjacent list items serialize without whitespace in the editor.
        for block in section.xpath(".//li | .//p | .//div"):
            block.tail = " " + (block.tail or "")
        content = " ".join(normalized(element.text_content()) for element in section if element is not labels[0])
        dates = [{"years": normalized(item.text_content())} for item in section.xpath(
            ".//*[contains(concat(' ', normalize-space(@class), ' '), ' company-meta ')]")]
        if content.strip():
            sections.append({"label": label, "content": content.strip(), "dates": dates})

    def selected(labels: tuple[str, ...]) -> list[dict]:
        return [section for section in sections if section["label"] in labels]

    skills = selected(("专业技能", "技能", "技术技能"))
    education = selected(("教育背景", "教育经历", "教育"))
    experience = selected(("项目经历", "实习经历", "工作经历", "工作经验", "实习经验"))
    # ASu uses a career-intent line in place of a standalone summary.
    resume = {
        "personalInfo": {"title": headline, "email": "present" if contact else ""},
        "summary": headline,
        "workExperience": [{"description": item["content"], **date}
                           for item in experience for date in (item["dates"] or [{}])],
        "education": [{"description": item["content"], **date}
                      for item in education for date in (item["dates"] or [{}])],
        "additional": {"technicalSkills": [item["content"] for item in skills]},
    }
    return resume, sections


def score_resume(source: str, jd_text: str, role: str, analysis: dict, candidate_facts: dict) -> dict:
    resume, sections = visible_resume(source)
    jd_text = normalized(jd_text)
    required = terms(analysis.get("required_skills", []), jd_text)
    preferred = terms(analysis.get("preferred_skills", []), jd_text)
    required_keys = {normalize_skill_key(term) for term in required}
    preferred = [term for term in preferred if normalize_skill_key(term) not in required_keys]
    keywords = terms([*required, *preferred, *analysis.get("keywords", [])], jd_text)
    matches = []
    missing = []
    injectable = []
    for term in keywords:
        locations = [section["label"] for section in sections if keyword_in_text(term, section["content"])]
        if locations:
            matches.append({"keyword": term, "locations": list(dict.fromkeys(locations))})
        elif any(keyword_in_text(term, normalized(value)) for value in candidate_facts.values()):
            injectable.append(term)
        else:
            missing.append(term)
    percentage = len(matches) * 100 / len(keywords) if keywords else None
    score = compute_ats_score(resume, {"role": normalized(role), "required_skills": required,
                                       "preferred_skills": preferred, "keywords": keywords},
                              percentage, missing, injectable)
    component = score["sub_scores"]
    suggestions = []
    if injectable:
        suggestions.append("事实档案含有以下术语，可以核对上下文后择要补充：" + "、".join(injectable[:5]))
    if missing:
        suggestions.append("核对这些 JD 关键词是否有对应经历：" + "、".join(missing[:5]))
    if component["title_match"] is not None and component["title_match"] < 100:
        suggestions.append("核对求职意向是否可以使用 JD 上的岗位名称。")
    if component["section_completeness"] < 100:
        suggestions.append("检查联系方式、求职意向、教育背景、专业技能和项目经历是否齐全。")
    if component["date_consistency"] is not None and component["date_consistency"] < 100:
        suggestions.append("统一日期格式，例如使用 YYYY.MM。")
    if not keywords:
        suggestions.append("JD 分析暂未提取到可核对的技术关键词。")
    return {**score, "ruleset": RULESET, "weights": WEIGHTS, "matched_keywords": matches,
            "missing_keywords": missing, "injectable_keywords": injectable, "recommendations": suggestions}
