import json
from pathlib import Path
from zipfile import ZipFile

from jobsearch_agents.delivery.keyword_placement import resume_stack_candidates
from jobsearch_agents.resume_sources import read_resume_profile, source_facts
from tools.check_ui_contract import FILES, STYLE_DIRS, inspect
from tools.init_workspace import initialize


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def test_ui_contract_checks_the_same_css_on_windows_and_in_git(tmp_path):
    styles = tmp_path / STYLE_DIRS["job"]
    styles.mkdir(parents=True)
    for name in FILES:
        source = (ROOT / STYLE_DIRS["job"] / name).read_text(encoding="utf-8")
        (styles / name).write_text(source, encoding="utf-8", newline="\r\n")
    contract = json.loads((ROOT / "ui-contract.json").read_text(encoding="utf-8"))
    assert inspect(tmp_path, "job")["files"] == contract["apps"]["job"]["files"]


def test_initialization_only_creates_missing_files(tmp_path):
    workspace = tmp_path / "workspace"
    materials = tmp_path / "separate"
    profile = materials / "个人资料"
    profile.mkdir(parents=True)
    candidate = profile / "candidate.md"
    candidate.write_bytes("保留现有档案\r\n".encode("utf-8"))
    created = initialize(workspace, materials)
    assert len(created) == 4 and candidate not in created
    assert (workspace / "AGENTS.md").is_file()
    assert candidate.read_bytes() == "保留现有档案\r\n".encode("utf-8")
    index = profile / "项目事实档案" / "index.json"
    assert json.loads(index.read_text(encoding="utf-8")) == {
        "version": 1, "verified_on": "", "projects": [],
    }
    assert not list(index.parent.glob("*.md"))
    assert initialize(workspace, materials) == []


def test_demo_archive_matches_the_offline_page():
    source = (DOCS / "demo.html").read_bytes()
    with ZipFile(DOCS / "media/demo.zip") as archive:
        assert archive.namelist() == ["demo.html"]
        assert archive.read("demo.html") == source
    assert b"default-src 'none'" in source
    assert b"form-action 'none'" in source


def test_examples_have_two_complete_projects_and_exported_files():
    example = DOCS / "examples"
    profile = read_resume_profile(example / "profile")
    facts = source_facts(profile)
    assert set(facts) == {f"{prefix}-{n:02}" for prefix in ("PAGE", "QUEUE") for n in range(1, 5)}
    assert all(len(set(resume_stack_candidates(value))) >= 3 for value in facts.values())
    assert "demo@example.org" in profile["candidate"]
    for role in ("backend", "retrieval"):
        assert "虚构岗位" in (example / f"{role}.md").read_text(encoding="utf-8")
        assert (example / f"{role}.pdf").read_bytes().startswith(b"%PDF-")
