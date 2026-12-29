# Windows 安装与构建

[首页](../README.md) · [使用指南](guide.md) · [本机目录](#本机目录)

已经装好知己时，双击安装目录的 `知己.exe` 即可，也可以把它固定到开始屏幕或任务栏。这里只在首次安装或更新程序时需要构建。**只更新 README 和文档时，无需替换任何程序文件。**

## 准备环境

- Windows x64、.NET Framework 4.8、Microsoft Edge WebView2 Runtime。本机安装并登录 Codex。
- 构建使用 Git、Python 3.13.12、Node.js 24、PyInstaller 6.22.3 和 .NET Framework 自带的 `csc.exe`。以下示例在 PowerShell 运行，前端使用 `npm.cmd`。
- 推荐安装到 `%LOCALAPPDATA%\Zhiji`。源码放在其下的 `source`，个人数据和构建输出放在仓库外。

## 从源码构建

第一次安装时，使用有仓库读取权限的账号克隆源码。已克隆的电脑直接进入已有的 `source` 目录。

```powershell
git clone https://github.com/thisshy/zhiji.git "$env:LOCALAPPDATA\Zhiji\source"
```

在单独的构建环境中安装依赖，生成前端文件并打包。

```powershell
Set-Location -LiteralPath "$env:LOCALAPPDATA\Zhiji\source"
py -3.13 -m venv "$env:TEMP\Zhiji-build"
$py = "$env:TEMP\Zhiji-build\Scripts\python.exe"
& $py -m pip install -r requirements.lock pyinstaller==6.22.3
npm.cmd ci --prefix web
npm.cmd run build --prefix web
& $py -X utf8 -B -m unittest discover -s tests
& $py -X utf8 -B scripts\build_windows.py --out "$env:TEMP\Zhiji-out"
```

构建脚本会从 NuGet 获取固定版本的 WebView2 SDK 并核对 SHA-256，已下载的包可放在输出目录复用。打包使用 `web/dist` 和程序依赖，不含私人记录和本机配置。

生成的 `%TEMP%\Zhiji-out\dist\知己` 中有两项需要一起放到安装根目录。

| 文件 | 用途 |
| --- | --- |
| `知己.exe` | 独立窗口和启动入口 |
| `_zhiji\` | 后台服务、内置界面、运行库和 WebView2 组件 |

升级前先从托盘「退出知己」，备份原来的入口和运行库，再成套替换这两项。保留原有 `config.json`、数据、模型和记忆。每台电脑的配置分别保管。

## 配置本机

**仅首次安装**时，在上面的 `source` 目录中用同一个 PowerShell 窗口初始化。台式机把 `laptop` 换成 `desktop`。已有配置的电脑跳过这一步。

```powershell
& $py -X utf8 -B -c "from pathlib import Path; from backend.common import setup; setup(Path.cwd().parent, 'laptop')"
```

在安装根目录核对 `config.json`。

| 字段 | 填写方式 |
| --- | --- |
| `machine`、`device`、`db_name` | 当前计算机名、`laptop` 或 `desktop`、`zhiji.db` |
| `owner_names`、`exclude_names` | 本人和其他使用者的姓名或关键词列表。没有匹配的对话先进入「待确认」 |
| `mobile_host`、`mobile_peer` | 可选。本机和指定手机各自的 Tailscale IPv4。固定网址使用本机地址和端口 18418 |
| `peer_url` | 可留空。仅用于在手机浏览器切换到另一台电脑 |

在「我的 → 高级设置 → 归属规则」里可直接设置分类。也可在安装根目录（与 config.json 同级）添加可选的 profile.json。规则留在当前电脑。以下示例中的称呼和项目均为虚构内容。

~~~json
{
  "default_name": "小舟",
  "owner_patterns": ["手工社", "Book[-_ ]?Club"],
  "exclude_patterns": ["合唱排练"],
  "memory_exclusions": ["示例代号"]
}
~~~

前两组匹配规则采用不区分大小写的正则表达式，排除规则优先。最后一组是筛选「仅本人」记忆时要跳过的字词。修改后重启生效，已导入的对话可在「我的 → 对话与归属」里手动调整。请勿把配置、运行数据和自己的对话截图提交到仓库。

完成配置后，可以先安装中文语义检索模型。下载失败时仍能使用关键词检索。第一条命令按需下载模型，第二条只做离线校验。详见[本地检索](retrieval.md)。

```powershell
& $py -X utf8 -B scripts\fetch_model.py
& $py -X utf8 -B scripts\fetch_model.py --check
```

安装根目录中应同时有 `知己.exe`、`_zhiji\ZhijiService.exe`、`_zhiji\web\index.html` 和 `config.json`。确认无误后，从 `source` 运行安装脚本。脚本检查计算机名和路径，收紧安装目录访问权限，并创建开机自启快捷方式。使用自选位置时，须在单独的「Zhiji」或「知己」目录安装，并在脚本后用 `-InstallRoot` 指定其完整路径。如需桌面快捷方式，可加 `-DesktopShortcut`。

```powershell
.\scripts\install.ps1
..\知己.exe
```

首次打开后，先检查[对话归属](guide.md#先分清是谁的对话)和[记忆与权限](guide.md#记忆与权限)。需要手机访问时再在电脑上[启用固定链接](guide.md#在手机上打开)。手机授权保存在本机。

## 可选的科研设置

首次可直接在「科研」中填写研究方向。需要给本机预设方向或允许关联服务器目录时，在安装目录的 `config.json` 旁新建 `research.json`，保存为 UTF-8 后重启后台。下面使用虚构主机名和路径。

```json
{
  "topics": "恒星光谱、时间序列",
  "hosts": {
    "research-box": ["/home/research/projects"]
  }
}
```

`topics` 是初始值，保存过的界面设置优先。`hosts` 的键使用本机已有的 SSH 主机名或别名，值填写允许的远程项目根目录。请勿在此处填写账号、密码或私钥。本机、SSH 和 WSL 中的 SSH 均需在项目详情点「关联取材目录」后才会读文件。SSH 需提前配好非交互登录、已知主机和远端 Python 3。

每个项目最多关联四个目录。每次在所选目录及下两层中读取少量近期 README、研究记录、报告或 TeX 手稿片段，交给 Codex 补充进展。选择范围尽量小，避免包含不打算用于分析的材料。目录和服务器配置留在本机。

## 本机目录

程序、源码和个人记录彼此分离。

| 目录 | 内容 |
|---|---|
| 知己.exe | Windows 桌面入口，可以固定到开始屏幕或任务栏 |
| `_zhiji` | WebView2 组件、后台 ZhijiService.exe、运行时和内置界面 |
| app/python | 维护源码时可使用的独立 Python 环境 |
| app/models | 中文语义模型与分词器 |
| source | Git 源码、测试、前端构建文件 |
| data | 本机数据库、可重建的搜索索引、运行标记、窗口位置和 WebView2 用户目录 |
| memory | 已确认的 Markdown 记忆 |
| reports | 按月份和年份导出的 HTML |
| logs | 滚动的运行日志 |
| profile.json | 可选的本机称呼与归属规则 |
| research.json | 可选的研究方向初始值和允许的 SSH 项目范围 |
| config.json | 本机身份、归属判断和手机访问范围，只存本机 |

数据库、配置、日志、模型、实际回顾和记忆都在 Git 仓库以外。安装脚本只收紧知己目录权限，保留当前用户、管理员和 SYSTEM 的访问权。数据库未另行加密，请按私人资料保管。

## 源码维护

现有维护环境使用官方嵌入版 Python 3.13.12。在 `python313._pth` 中加入 `Lib\site-packages`、`..\..\source` 并启用 `import site`，用 `uv pip install --target` 将 `requirements.lock` 中的依赖安装到嵌入版的 `site-packages`。已打包的程序使用 `_zhiji` 中的运行库。

从 `source` 目录运行下面的命令，可测试并以源码方式启动后台。若沿用前面的虚拟环境，保留原有的 `$py` 值即可。请先退出正在运行的知己。

```powershell
$py = '..\app\python\python.exe'
& $py -X utf8 -B scripts\fetch_model.py --check
& $py -X utf8 -B -m unittest discover -s tests
npm.cmd ci --prefix web
npm.cmd run build --prefix web
& $py -X utf8 -B -m backend.launcher --quiet
```

托盘运行时，可在本机通过 PowerShell 触发一次对话更新。请求成功表示任务已接收，重复提交会返回 409。查询状态时，`running.refresh` 只在更新期间出现，`lastScan` 记录上次读完本机对话的时间。

```powershell
$headers = @{ 'X-Zhiji' = '1' }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:18417/api/refresh -Headers $headers
Invoke-RestMethod -Uri http://127.0.0.1:18417/api/state -Headers $headers |
    Select-Object running, lastScan
```

[回到首页](../README.md) · [数据与隐私](guide.md#数据与隐私)
