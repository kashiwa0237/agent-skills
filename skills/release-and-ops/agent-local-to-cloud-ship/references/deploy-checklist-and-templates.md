# 本地验收、干净打包与云端 7×24 部署模板

## 1. 本地 PowerShell 冒烟验收清单

1. 先关闭 Jupyter Notebook 内核（避免同 App ID 双端抢消息）。
2. 在项目根目录执行：
   ```powershell
   .venv\Scripts\python -X utf8 -u feishu_bot.py
   ```
3. 确认控制台输出 `connected to wss://...`，在手机端依次验证：
   - 0-Token 快捷指令：`/帮助`、`/历史`、`/日志`；
   - 完整新查询（验证并行节点 + 卡片渲染 + 缓存写入）；
   - 连续追问与档位切换（验证 SQLite `session_memory` 生效，无线程报错）；
   - 验证完毕后 `Ctrl + C` 停止本地进程。

## 2. 安全打包脚本（严格排除密钥与本地数据）

```python
import py_compile, zipfile
from pathlib import Path

ROOT = Path.cwd()
# 先对全部源码做语法编译检查
for py in [ROOT / 'feishu_bot.py', *(ROOT / 'src').rglob('*.py')]:
    py_compile.compile(str(py), doraise=True)

zip_path = ROOT / f'{ROOT.name}-deploy.zip'
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
    for f in ('feishu_bot.py', 'langgraph.json', 'requirements.txt', '.env.example', '.gitignore'):
        p = ROOT / f
        if p.exists():
            zf.write(p, arcname=f)
    for p in (ROOT / 'src').rglob('*.py'):
        if '__pycache__' not in p.parts:
            zf.write(p, arcname=str(p.relative_to(ROOT)))
print('打包完成（零密钥）：', zip_path)
```

## 3. Ubuntu 轻量云服务器初始化（防 `/root` 权限坑）

先将 `<project>-deploy.zip` 上传至 `/tmp/`，登录云端终端执行：

```bash
mkdir -p ~/<project-name>
unzip -o /tmp/<project-name>-deploy.zip -d ~/<project-name>
cd ~/<project-name>

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt

cp .env.example .env
nano .env            # 单独填写真实密钥
chmod 600 .env       # 锁死仅属主可读
```

## 4. `systemd` 7×24 守护进程注册

```bash
sudo tee /etc/systemd/system/<service-name>.service > /dev/null << EOF
[Unit]
Description=LangGraph Multi-Agent Feishu Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$HOME/<project-name>
Environment="PYTHONUTF8=1"
ExecStart=$HOME/<project-name>/.venv/bin/python -X utf8 -u $HOME/<project-name>/feishu_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now <service-name>
sudo systemctl status <service-name> --no-pager
```

常用运维命令：
- 实时日志：`sudo journalctl -u <service-name> -f`
- 更新 `.env` 或代码后重启：`sudo systemctl restart <service-name>`
- 停止服务：`sudo systemctl stop <service-name>`

## 5. PowerShell 同步新 Skill 到 GitHub 仓库

```powershell
# 确认无敏感路径与凭据泄漏后提交推送
git -C <agent-skills-repo> status
git -C <agent-skills-repo> add skills/<category>/<skill-name> README.md marketplace.json
git -C <agent-skills-repo> commit -m "feat(skills): add <skill-name>"
git -C <agent-skills-repo> push origin main
```
