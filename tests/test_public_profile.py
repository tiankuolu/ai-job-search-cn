from jobsearch_agents.delivery.generation import confirmed_fields
from jobsearch_agents.delivery.greeting import application_greeting


def test_education_is_loaded_from_the_candidate_file():
    profile = {
        "candidate": """# 候选人档案

- 姓名：示例候选人

## 教育背景

| 时间 | 学校 | 学位 / 专业 | GPA |
|---|---|---|---|
| 2023–2027 | 示例大学 | 本科 / 软件工程 | |
""",
        "preferences": "# 求职偏好",
    }
    personal = confirmed_fields(profile)
    assert personal["name"] == "示例候选人"
    assert [item["school"] for item in personal["education"]] == ["示例大学"]
    assert personal["education"][0]["gpa"] == ""


def test_configured_greeting_and_generic_default():
    title = "开发实习生"
    assert application_greeting(title)[0] == "您好，我想申请贵公司的开发实习生岗位，期待进一步沟通。"
    preferences = '---\ngreeting: "您好，我想了解{title}岗位。"\n---\n# 求职偏好'
    assert application_greeting(title, preferences)[0] == "您好，我想了解开发实习生岗位。"
