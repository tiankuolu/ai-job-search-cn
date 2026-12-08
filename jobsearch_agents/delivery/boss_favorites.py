import re
import unicodedata
from urllib.parse import parse_qs, urlsplit


EMPTY_FAVORITES = "暂时未有关注的职位"


def boss_job_id(url: str) -> str:
    parsed = urlsplit(url)
    match = re.fullmatch(r"/job_detail/([A-Za-z0-9_~-]+)\.html", parsed.path)
    return match[1] if parsed.hostname == "www.zhipin.com" and match else ""


def favorite_job_links(page: dict, number: int) -> dict[str, str]:
    if "当前登录状态已失效" in page["text"]:
        raise ValueError("招聘浏览器中的 BOSS 登录已失效，请重新登录后导入")
    parsed = urlsplit(page["url"])
    query = parse_qs(parsed.query)
    if (parsed.hostname != "www.zhipin.com" or parsed.path != "/web/geek/recommend"
            or query.get("tab") != ["4"] or query.get("sub") != ["1"]
            or query.get("page", ["1"]) != [str(number)]):
        raise ValueError(f"第 {number} 页未打开职位收藏，请检查工作台招聘浏览器的 BOSS 登录状态")
    links = {}
    for link in page["links"]:
        url = link["href"]
        identifier = boss_job_id(url)
        # 同一页面还会展示「对我感兴趣的」和推荐岗位。
        if identifier and parse_qs(urlsplit(url).query).get("ka") == [f"personal_interest_job_{identifier}"]:
            links.setdefault(identifier, url)
    if not links and EMPTY_FAVORITES not in page["text"]:
        raise ValueError(f"第 {number} 页未读到收藏列表，请检查招聘浏览器中的页面")
    return links


def same_boss_job(job: dict, url: str, fields: dict | None = None) -> bool:
    existing_id = boss_job_id(job.get("url") or "")
    if not existing_id and job.get("platform") == "boss":
        existing_id = job.get("platform_id") or ""
    if existing_id:
        return existing_id == boss_job_id(url)
    if not fields or job.get("url") or job.get("platform") not in {"manual", "boss", None}:
        return False
    # 旧的手动导入可能没存招聘链接，按完整公司与岗位名称核对。
    for key in ("company", "title"):
        left = "".join(unicodedata.normalize("NFKC", job.get(key) or "").casefold().split())
        right = "".join(unicodedata.normalize("NFKC", fields.get(key) or "").casefold().split())
        if not left or left != right:
            return False
    return True
