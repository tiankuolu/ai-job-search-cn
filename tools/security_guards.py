import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PRIVATE_PATHS = (
    'salary_data.json', '.env', '.env.local', 'job_search_tracker.csv',
    'cv/chinese/main_personal.tex', 'cover_letters/chinese/cover_personal.tex',
    '.artifacts/analysis-result.json',
    'runs/trace.json',
    '求职材料/个人资料/candidate.md',
    'browser-data/Default/Cookies', 'cookies/session.json',
    'runs/delivery/recruitment/browser-profile/Default/Cookies',
    'runs/delivery/recruitment/receipts/example/result.json',
    'url-browser/Default/Cookies', 'recruitment/receipts/example/result.json',
    'session.db', 'conversation.sqlite3', 'private.pem', 'private.key',
    'browser-profile/Default/Cookies', 'credentials.json', 'secrets/token.txt',
    'jobsearch-workspace/AGENTS.md', '个人资料/项目事实档案/index.json',
    '岗位记录/inbox/job.md', '面试准备/notes.md', 'state.sqlite-wal',
    'run-integration.env.ps1', 'session.har', 'session.zip', 'my-resume.pdf',
    'browser.mp4', 'private.p12', 'private.pfx',
    '.streamlit/secrets.toml',
)
PUBLIC_PATHS = (
    'AGENTS.md', '.agents/skills/china-job-search/SKILL.md',
    'markets/china/workflows/index.md', 'markets/china/profile/candidate.md',
    'markets/china/sources.json', 'cv/chinese/main_example.tex',
    'cover_letters/chinese/cover_example.tex',
    'docs/demo.html', 'docs/media/demo.zip', 'docs/media/showcase.mp4',
    'docs/examples/backend.pdf', 'docs/examples/retrieval.pdf',
    'recruitment_service/service.py', 'recruitment_service/LICENSE', 'tools/check_recruitment.py',
)
PRIVATE_DIRECTORIES = {
    'runs', '.artifacts', 'browser-data', 'browser-profile', 'url-browser', 'user-data', 'cookies', 'receipts',
    'secrets', '求职材料', 'jobsearch-materials', 'jobsearch-workspace', '个人资料',
    '岗位记录', '面试准备',
}
FORBIDDEN_SCRIPTS = {'preinstall', 'install', 'postinstall', 'prepare', 'prepack'}


def ignored_paths(paths: tuple[str, ...]) -> set[str]:
    result = subprocess.run(
        ['git', 'check-ignore', '--no-index', '-z', '--stdin'],
        input=('\0'.join(paths) + '\0').encode('utf-8'),
        cwd=ROOT, capture_output=True,
    )
    if result.returncode not in (0, 1):
        result.check_returncode()
    return set(result.stdout.decode('utf-8').rstrip('\0').split('\0')) - {''}


def validate_workspace() -> list[str]:
    errors = []
    ignored = ignored_paths(PRIVATE_PATHS)
    for path in PRIVATE_PATHS:
        if path not in ignored:
            errors.append(f'个人资料路径缺少 Git 忽略保护：{path}')
    for path in ignored_paths(PUBLIC_PATHS):
        errors.append(f'公共工作流或模板被 Git 忽略：{path}')
    tracked = subprocess.run(
        ['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode('utf-8').rstrip('\0').split('\0')
    for relative in tracked:
        if not relative:
            continue
        path = Path(relative)
        name = path.name.lower()
        local_config = (name == '.env' or (name.startswith('.env.') and not name.endswith('.example'))
                        or name.endswith('.env.ps1') or (name.endswith('.json') and
                        ('credentials' in name or 'cookies' in name)))
        private_directory = PRIVATE_DIRECTORIES.intersection(part.lower() for part in path.parts)
        private_format = (path.suffix.lower() in {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.p12', '.pfx', '.har'}
                          or any(ext in name for ext in ('.db-', '.sqlite-', '.sqlite3-'))
                          or (path.suffix.lower() in {'.pdf', '.zip'} and relative not in PUBLIC_PATHS))
        if local_config or private_directory or private_format or relative == '.streamlit/secrets.toml':
            errors.append(f'Git 跟踪了私人配置或运行资料：{relative}')
    if not (ROOT / '.agents/skills/china-job-search/SKILL.md').is_file():
        errors.append('缺少中国求职技能入口')
    for manifest in ROOT.glob('.agents/**/package.json'):
        if 'node_modules' in manifest.parts:
            continue
        data = json.loads(manifest.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise TypeError(f'{manifest}：依赖清单必须为 JSON 对象')
        scripts = data.get('scripts', {})
        if not isinstance(scripts, dict):
            raise TypeError(f'{manifest}：scripts 必须为 JSON 对象')
        for name in FORBIDDEN_SCRIPTS.intersection(scripts):
            errors.append(f'{manifest.relative_to(ROOT)}：禁止自动执行 {name}')
        if 'trustedDependencies' in data:
            errors.append(f'{manifest.relative_to(ROOT)}：禁止启用依赖自动执行')
    return errors


def main() -> int:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    errors = validate_workspace()
    if errors:
        print('\n'.join(errors))
        return 1
    print('security_guards: OK（个人资料保护、公共入口和依赖清单）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
