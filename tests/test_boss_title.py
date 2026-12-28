import pytest

from jobsearch_agents.delivery.url_imports import boss_job_document, boss_job_heading


def test_boss_import_uses_visible_job_heading_on_closed_detail_page():
    detail = {
        "title": "Agent评测与应用实习生有前途吗_示例公司Agent评测与应用实习生就业前景-BOSS直聘",
        "description": "参与 Agent 评测与优化。",
        "text": ("首页\n消息\n职位已关闭\nAgent评测与应用实习生 260-310元/天\n"
                 "北京 4天/周 4个月 本科\n查看更多优选职位\n公司基本信息\n示例公司\n职位描述"),
    }
    description, fields = boss_job_document(detail, "https://www.zhipin.com/job_detail/example.html")
    assert fields["title"] == "Agent评测与应用实习生"
    assert description.startswith("260-310元/天\n北京 4天/周 4个月 本科")


def test_boss_import_requires_visible_job_title():
    detail = {"title": "「Agent实习生招聘」-BOSS直聘", "description": "岗位职责", "text": "职位描述\n岗位职责"}
    with pytest.raises(ValueError, match="岗位名称"):
        boss_job_document(detail, "https://www.zhipin.com/job_detail/example.html")


def test_latest_tag_with_available_chat_action_is_open():
    detail = {"text": "消息\n最新\nAI应用开发实习生（北京/杭州） 250-330元/天\n北京 4天/周 3个月 本科\n取消感兴趣 立即沟通\n公司基本信息"}
    title, status, _, _ = boss_job_heading(detail)
    assert title == "AI应用开发实习生（北京/杭州）"
    assert status == "招聘中"
