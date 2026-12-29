# systemd 守护进程与飞书 Card Schema 2.0 模板

## 1. Ubuntu 通用 systemd 一键注册命令

```bash
sudo tee /etc/systemd/system/feishu-agent.service > /dev/null << EOF
[Unit]
Description=Feishu WebSocket Multi-Agent Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$HOME/your-bot-project
Environment="PYTHONUTF8=1"
ExecStart=$HOME/your-bot-project/.venv/bin/python -X utf8 -u $HOME/your-bot-project/feishu_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now feishu-agent
sudo systemctl status feishu-agent --no-pager
```

常用运维命令：
- 实时看日志：`sudo journalctl -u feishu-agent -f`
- 拉取 GitHub 更新并重启：`cd ~/your-bot-project && git pull && sudo systemctl restart feishu-agent`

## 2. 飞书 Card Schema 2.0 极简骨架

```python
card_v2 = {
    "schema": "2.0",
    "config": {"wide_screen_mode": True},
    "header": {
        "template": "blue",  # 支持 blue / turquoise / green / orange 等
        "title": {"tag": "plain_text", "content": "卡片主标题"},
        "subtitle": {"tag": "plain_text", "content": "副标题摘要"},
    },
    "body": {
        "elements": [
            {"tag": "markdown", "content": "<text_tag color='green'>首选</text_tag> **核心结论**"},
            {"tag": "hr"},
            {"tag": "markdown", "content": "补充说明与行动建议"},
        ]
    },
}
```
