"""
WebMonitor 测试程序
直接推送最新的一条内容，不做去重判断
"""

import io
import sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import json
import smtplib
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formatdate


CONFIG_FILE = "config.json"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
DEFAULT_TIMEOUT = 10


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_page(url):
    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
    response.raise_for_status()
    # 自动检测编码
    encoding = response.apparent_encoding or response.encoding or 'utf-8'
    response.encoding = encoding
    return response.text


def parse_html(html, selector, base_url=""):
    soup = BeautifulSoup(html, "html.parser")
    elements = soup.select(selector)

    items = []
    for elem in elements:
        title = elem.get_text(strip=True)
        link = ""

        if elem.name == "a":
            link = elem.get("href", "")
        else:
            link_elem = elem.find("a")
            if link_elem:
                link = link_elem.get("href", "")

        # 处理相对链接
        if link and not link.startswith("http"):
            if link.startswith("../"):
                # ../../info/1018/1866.htm -> /info/1018/1866.htm
                parts = link.split("/")
                up_count = parts.count("..")
                remaining = "/".join(parts[up_count:])
                base = "/".join(base_url.split("/")[:-(up_count + 1)])
                link = base + "/" + remaining
            elif link.startswith("/"):
                # /abc/def.htm -> https://host/abc/def.htm
                from urllib.parse import urlparse
                parsed = urlparse(base_url)
                link = f"{parsed.scheme}://{parsed.netloc}{link}"

        if title:
            items.append({"title": title, "link": link})

    return items


def send_email(config, subject, content):
    smtp_server = config["smtp_server"]
    smtp_port = config["smtp_port"]
    smtp_user = config["smtp_user"]
    smtp_code = config["smtp_code"]
    recv_emails = config["recv_emails"].split(",")

    msg = MIMEMultipart()
    msg["From"] = smtp_user
    msg["To"] = ",".join(recv_emails)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg.attach(MIMEText(content, "plain", "utf-8"))

    with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
        server.login(smtp_user, smtp_code)
        server.sendmail(smtp_user, recv_emails, msg.as_string())

    return True


def send_email_html(config, subject, html_content):
    """发送HTML邮件"""
    smtp_server = config["smtp_server"]
    smtp_port = config["smtp_port"]
    smtp_user = config["smtp_user"]
    smtp_code = config["smtp_code"]
    recv_emails = config["recv_emails"].split(",")

    msg = MIMEMultipart("alternative")
    msg["From"] = smtp_user
    msg["To"] = ",".join(recv_emails)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)

    # 添加纯文本版本（兼容不支持HTML的邮件客户端）
    text_content = "WebMonitor 监控更新通知，请使用支持HTML的邮件客户端查看详情。"
    msg.attach(MIMEText(text_content, "plain", "utf-8"))
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
        server.login(smtp_user, smtp_code)
        server.sendmail(smtp_user, recv_emails, msg.as_string())

    return True


def main():
    config = load_config()
    tasks = config["tasks"]

    all_updates = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for task in tasks:
        print(f"\n测试任务: {task['name']}")
        print(f"URL: {task['url']}")
        print(f"Selector: {task['selector']}")

        # 获取页面
        html = fetch_page(task["url"])
        items = parse_html(html, task["selector"], task["url"])

        if not items:
            print("未提取到任何内容")
            continue

        # 取最新的一条
        latest = items[0]
        print(f"最新内容: {latest['title']}")
        print(f"链接: {latest['link']}")

        all_updates.append({
            "task_name": task["name"],
            "url": task["url"],
            "title": latest["title"],
            "link": latest["link"]
        })

    # 合并发送一封邮件
    if all_updates:
        subject = "【WebMonitor】多任务监控更新通知"

        html_content = """<html>
<head>
<style>
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #333; }
.container { max-width: 600px; margin: 0 auto; padding: 20px; }
.header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 8px 8px 0 0; }
.header h1 { margin: 0; font-size: 20px; }
.content { background: #f9f9f9; padding: 20px; }
.task { background: white; margin-bottom: 15px; padding: 15px; border-radius: 8px; border-left: 4px solid #667eea; }
.task-name { font-weight: bold; color: #667eea; margin-bottom: 8px; }
.task-url { font-size: 12px; color: #999; margin-bottom: 8px; }
.item { padding: 8px 0; border-bottom: 1px solid #eee; }
.item:last-child { border-bottom: none; }
.item-title { font-weight: 500; }
.item-link a { color: #667eea; text-decoration: none; }
.item-link a:hover { text-decoration: underline; }
.footer { background: #333; color: #999; padding: 15px; text-align: center; font-size: 12px; border-radius: 0 0 8px 8px; }
</style>
</head>
<body>
<div class="container">
<div class="header">
<h1>📢 WebMonitor 监控更新通知</h1>
</div>
<div class="content">
"""

        for update in all_updates:
            html_content += f"""<div class="task">
<div class="task-name">📌 {update['task_name']}</div>
<div class="task-url">监控地址：{update['url']}</div>
<div class="item">
<div class="item-title">{update['title']}</div>
<div class="item-link"><a href="{update['link']}" target="_blank">查看详情 →</a></div>
</div>
</div>
"""

        html_content += f"""</div>
<div class="footer">
<p>推送时间：{now}</p>
<p>此邮件由 WebMonitor 自动发送</p>
</div>
</div>
</body>
</html>"""

        send_email_html(config["global"], subject, html_content)
        print(f"\n邮件发送成功，共 {len(all_updates)} 条内容")


if __name__ == "__main__":
    main()