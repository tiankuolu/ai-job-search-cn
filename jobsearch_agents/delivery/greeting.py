import frontmatter


def application_greeting(title: str, preferences: str = "") -> tuple[str, list[str]]:
    template = frontmatter.loads(preferences).get("greeting")
    if isinstance(template, str) and template.strip():
        return template.strip().replace("{title}", title), ["PERSONAL"]
    if title.strip():
        return f"您好，我想申请贵公司的{title}岗位，期待进一步沟通。", ["PERSONAL"]
    return "您好，我想了解贵公司的招聘机会，期待进一步沟通。", ["PERSONAL"]
