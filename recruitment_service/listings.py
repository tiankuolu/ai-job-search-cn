"""Read visible listings and full descriptions. Search never opens a chat."""
from __future__ import annotations

from collections.abc import Iterator
import re
from urllib.parse import urlencode, urljoin, urlsplit

from playwright.sync_api import BrowserContext, Page, TimeoutError as BrowserTimeout

from .browser import SITES, check_page, job_id, navigate, temporary_tab


BOSS = "https://www.zhipin.com"
TITLE = ".job-banner h1:visible, .job-name .name:visible"
COMPANY = ".sider-company .company-info a[title], .company-info .company-name, .sider-company .company-info a"
EMPTY = re.compile("暂无满足条件的职位|暂无相关职位|没有找到相关职位|未找到相关职位|暂无职位")
LIST = {
    "boss": "li.job-card-box, li.job-card-wrapper, .job-list-box a.job-name[href*='/job_detail/']",
    "liepin": "a[href*='/job/']",
    "shixiseng": "a[href*='/intern/inn_']",
    "nowcoder": ".job-card-item a[href*='/jobs/detail/']",
}
# title, employer, location, salary, job summary, long description
FIELDS = {
    "liepin": (".job-title", ".company-info-container .company-card .name",
               ".job-properties > span", ".salary", ".job-properties", "[data-selector='job-intro-content']"),
    "shixiseng": (".new_job_name", ".com-name", ".job_position", ".job_money", ".job_msg", ".job_detail"),
    "nowcoder": ("h1.title", ".job-detail-wrap .tw-whitespace-pre-wrap", ".info .extra .el-tooltip",
                 ".info .salary", ".info .extra", ".job-detail-infos"),
}


def text(page: Page, selector: str) -> str:
    element = page.locator(selector).first
    return element.inner_text().strip() if element.count() else ""


def following(body: str, label: str) -> str:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    return next((value for key, value in zip(lines, lines[1:]) if key == label), "")


def boss_detail(context: BrowserContext, url: str) -> dict:
    identifier = job_id(url)
    with temporary_tab(context) as page:
        navigate(page, url)
        page.locator(".job-sec-text").first.wait_for(timeout=20_000)
        check_page(page, expected_path=urlsplit(url).path)
        body = page.locator("body").inner_text()
        description = text(page, ".job-sec-text")
        if not description or job_id(page.url) != identifier:
            raise ValueError("岗位详情为空或页面发生跳转，已停止导入")
        company = text(page, COMPANY) or following(body, "公司基本信息")
        return dict(platform_id=identifier, url=page.url, text=body, title=page.title(),
                    job_title=text(page, TITLE), description=description, company=company,
                    city=text(page, ".job-banner .text-city, .job-banner .job-area") or following(body, "工作地址"),
                    salary=text(page, ".job-banner .salary, .info-primary .salary"))


def favorites(context: BrowserContext, number: int) -> dict:
    if number < 1:
        raise ValueError("收藏页码必须大于零")
    with temporary_tab(context) as page:
        navigate(page, f"{BOSS}/web/geek/recommend?tab=4&sub=1&page={number}&tag=4&ka=header-personal")
        links = page.locator("a[href*='ka=personal_interest_job_']")
        empty = page.get_by_text("暂时未有关注的职位")
        expired = page.get_by_text("当前登录状态已失效")
        links.or_(empty).or_(expired).first.wait_for(state="attached", timeout=15_000)
        check_page(page, expected_path="/web/geek/recommend")
        if expired.first.is_visible():
            raise ValueError("BOSS 登录已失效，请重新登录后导入收藏")
        return {"url": page.url, "text": "暂时未有关注的职位" if empty.first.is_visible() else "",
                "links": links.evaluate_all("items => items.map(a => ({href:a.href}))")}


def search_url(platform: str, keyword: str, index: int) -> str:
    base = f"https://{SITES[platform]}"
    intern = keyword if "实习" in keyword else keyword + " 实习"
    if platform == "boss":
        return base + "/web/geek/jobs?" + urlencode({"city": "101010100", "experience": "108", "query": intern})
    if platform == "liepin":
        return base + "/zhaopin/?" + urlencode({"city": "010", "dq": "010", "key": intern, "currentPage": index})
    if platform == "shixiseng":
        return base + "/interns?" + urlencode({"keyword": keyword, "city": "北京", "type": "intern", "page": index + 1})
    return base + "/jobs/intern/center"


def boss_links(page: Page) -> Iterator[str]:
    cards = page.locator(LIST["boss"])
    more = page.locator("a.more-job-btn[href*='/job_detail/']").first
    visited = 0
    for _ in range(12):
        count = cards.count()
        while visited < count:
            card = cards.nth(visited)
            visited += 1
            href = card.evaluate("""c => (c.matches('a[href]') ? c :
                c.querySelector("a[href*='/job_detail/']"))?.href""")
            if not href:
                previous = more.get_attribute("href") if more.count() else None
                card.click()
                if previous:
                    try:
                        page.wait_for_function("""old => document.querySelector('a.more-job-btn')
                            ?.getAttribute('href') !== old""", arg=previous, timeout=2_000)
                    except BrowserTimeout:
                        # An already selected card may keep its link. The detail page itself supplies all fields.
                        pass
                more.wait_for()
                href = more.get_attribute("href")
            if href:
                yield urljoin(page.url, href)
        if not count:
            break
        cards.nth(count - 1).scroll_into_view_if_needed()
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        try:
            cards.nth(count).wait_for(state="attached", timeout=2_800)
        except BrowserTimeout:
            break


def links(page: Page, platform: str, keyword: str) -> Iterator[str]:
    selector = LIST[platform]
    for index in range(5):
        if index == 0 or platform not in {"boss", "nowcoder"}:
            navigate(page, search_url(platform, keyword, index), platform, same_path=False)
        if platform == "nowcoder" and index == 0:
            query = page.get_by_placeholder("请输入公司名或职位名搜索")
            query.fill(keyword)
            query.press("Enter")
            page.wait_for_timeout(1_000)
        cards = page.locator(selector)
        cards.or_(page.get_by_text(EMPTY)).first.wait_for(state="attached", timeout=20_000)
        check_page(page, platform)
        if not cards.count():
            break
        if platform == "boss":
            yield from boss_links(page)
            break
        urls = cards.evaluate_all("items => [...new Set(items.map(a => a.href))]")
        yield from urls
        if platform == "nowcoder":
            button = page.locator(".el-pagination .btn-next")
            if not button.count() or button.is_disabled():
                break
            button.click()
            page.wait_for_function("([s,old]) => document.querySelector(s)?.href !== old",
                                   arg=[selector, urls[0]], timeout=8_000)


def listing(context: BrowserContext, platform: str, url: str) -> dict:
    if platform == "boss":
        result = boss_detail(context, url)
        result["title"] = result.pop("job_title")
        result.pop("text")
    else:
        with temporary_tab(context) as page:
            navigate(page, url, platform)
            selectors = FIELDS[platform]
            page.locator(selectors[-1]).first.wait_for(timeout=20_000)
            check_page(page, platform, expected_path=urlsplit(url).path)
            title, company, city, salary, summary, description = (text(page, s) for s in selectors)
            if platform == "nowcoder" and "·" in company:
                company = company.rsplit("·", 1)[0].strip()
            result = dict(platform_id=urlsplit(url).path, title=title, company=company, city=city, salary=salary,
                          url=url, description="\n\n".join(filter(None, (summary, description))))
    if not all(result[k] for k in ("title", "company", "description")):
        raise ValueError("岗位未显示完整的职位、公司或 JD，请在招聘浏览器中检查页面")
    if any(re.search(r"[\ue000-\uf8ff]", result[k]) for k in ("title", "company", "description")):
        raise ValueError("岗位原文有无法识别的字符，请手动添加完整 JD")
    return result


def search(context: BrowserContext, platform: str, data: dict) -> list[dict]:
    keywords, limit = data.get("keywords"), data.get("limit", 0)
    if (data.get("city") != "101010100" or type(limit) is not int or not 1 <= limit <= 100
            or not isinstance(keywords, list) or not 1 <= len(keywords) <= 10
            or any(not isinstance(k, str) or not k.strip() for k in keywords)):
        raise ValueError("请选择北京实习岗位，填写 1 至 10 个关键词，数量为 1 至 100")
    seen: set[str] = set()
    result = []
    with temporary_tab(context) as page:
        for keyword in dict.fromkeys(k.strip() for k in keywords):
            for url in links(page, platform, keyword):
                try:
                    identifier = job_id(url, platform)
                except ValueError:
                    continue
                if identifier in seen:
                    continue
                seen.add(identifier)
                job = listing(context, platform, url)
                if platform == "boss" or "北京" in job["city"]:
                    result.append(job)
                if len(result) >= limit:
                    return result
    return result
