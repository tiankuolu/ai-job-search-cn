param(
    [switch]$InstallDependencies,
    [switch]$SkipBuild,
    [ValidateSet('msedge', 'chrome', 'chromium')][string]$RecruitmentBrowser,
    [ValidateRange(1, 65535)][int]$Port = 8765,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $savedConfiguration = Join-Path $PSScriptRoot 'runs\run-integration.env.ps1'
    if ((-not $Check) -and (-not $env:JOBSEARCH_LLM_API_KEY) -and (Test-Path -LiteralPath $savedConfiguration)) {
        $null = . $savedConfiguration
    }
    $localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if ($RecruitmentBrowser -and $InstallDependencies -and -not (Test-Path -LiteralPath $localPython)) {
        py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw '创建本地 Python 3.11 虚拟环境失败。' }
    }
    $python = 'py'
    $pythonArgs = @('-3.11', '-X', 'utf8')
    if (Test-Path -LiteralPath $localPython) {
        $python = $localPython
        $pythonArgs = @('-X', 'utf8')
    }
    if ($InstallDependencies) {
        & $python @pythonArgs -m pip install -r requirements-web.txt
        if ($LASTEXITCODE -ne 0) { throw 'Python 依赖安装失败。' }
    }
    & $python @pythonArgs -c "import fastapi, uvicorn, openai, httpx, jsonpatch, jsonpointer, lxml, markdown_it, playwright, pymupdf"
    if ($LASTEXITCODE -ne 0) { throw '请为当前启动命令加上 -InstallDependencies 安装依赖。' }
    if (-not $SkipBuild) {
        Push-Location -LiteralPath (Join-Path $PSScriptRoot 'frontend')
        try {
            if ($InstallDependencies -or -not (Test-Path -LiteralPath 'node_modules')) {
                npm.cmd ci --no-audit --no-fund
                if ($LASTEXITCODE -ne 0) { throw 'React 依赖安装失败。' }
            }
            npm.cmd run build
            if ($LASTEXITCODE -ne 0) { throw 'React 界面构建失败。' }
        }
        finally { Pop-Location }
    }
    if (-not (Test-Path -LiteralPath 'frontend\dist\index.html')) { throw '缺少前端构建文件，请运行 .\start-web.ps1。' }
    if ($Check) {
        if (-not $RecruitmentBrowser) { throw '请运行 .\start-integrated.ps1 -Check 自检内置招聘服务。' }
        & $python @pythonArgs -m tools.check_recruitment --channel $RecruitmentBrowser
        if ($LASTEXITCODE -ne 0) { throw '内置招聘服务自检未通过。' }
        return
    }
    $webArgs = @('-m', 'jobsearch_agents.web', '--port', "$Port")
    if ($RecruitmentBrowser) {
        & $python @pythonArgs tools/init_workspace.py
        if ($LASTEXITCODE -ne 0) { throw '创建资料目录失败，请检查写入权限。' }
        $webArgs += @('--recruitment-browser', $RecruitmentBrowser)
        Write-Host '内置招聘服务已启用，仅限非商业用途。请在「平台与设置」中打开登录浏览器。'
    }
    Write-Host "求职 Agent 工作台：http://127.0.0.1:$Port"
    & $python @pythonArgs @webArgs
    if ($LASTEXITCODE -ne 0) { throw '求职 Agent 服务已异常终止。' }
}
finally { Pop-Location }
