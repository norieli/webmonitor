"""
WebMonitor - 网页监控推送系统
定时监控网页更新并通过邮件推送通知
"""

import json
import os
import sys
import time
import hashlib
import smtplib
import logging
import io
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formatdate
from typing import List, Dict, Any, Optional

import requests
from bs4 import BeautifulSoup


def setup_console_encoding():
    """设置控制台编码为 UTF-8，解决 Windows 中文乱码"""
    if sys.platform == "win32":
        try:
            # Windows 上设置控制台编码为 UTF-8
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except Exception:
            # 如果失败，尝试设置代码页
            try:
                os.system('chcp 65001 > nul')
            except Exception:
                pass

# 文件路径
CONFIG_FILE = "config.json"
HISTORY_FILE = "history.json"
LOG_FILE = "log.txt"

# 请求配置
DEFAULT_TIMEOUT = 10
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# 重试配置
MAX_RETRIES = 3
RETRY_DELAY = 30


class UTF8ConsoleHandler(logging.StreamHandler):
    """自定义控制台处理器，支持 UTF-8 编码输出"""

    def __init__(self, stream=None):
        super().__init__(stream)
        self.stream = stream or sys.stdout
        # 尝试使用 UTF-8 编码
        try:
            self.stream.reconfigure(encoding='utf-8')
        except Exception:
            pass

    def emit(self, record):
        try:
            msg = self.format(record)
            # 尝试使用 UTF-8 编码写入
            try:
                self.stream.reconfigure(encoding='utf-8')
            except Exception:
                pass
            self.stream.write(msg + self.terminator)
            self.flush()
        except Exception:
            self.handleError(record)


def setup_logging():
    """配置日志记录"""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        encoding="utf-8"
    )
    console = UTF8ConsoleHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logging.getLogger().addHandler(console)


def load_config() -> Dict[str, Any]:
    """加载配置文件"""
    if not os.path.exists(CONFIG_FILE):
        logging.error(f"配置文件 {CONFIG_FILE} 不存在")
        raise FileNotFoundError(f"配置文件 {CONFIG_FILE} 不存在")

    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        config = json.load(f)

    # 验证必要配置
    required_fields = ["global", "tasks"]
    for field in required_fields:
        if field not in config:
            raise ValueError(f"配置文件缺少必要字段: {field}")

    required_global = ["smtp_server", "smtp_port", "smtp_user", "smtp_code", "recv_emails"]
    for field in required_global:
        if field not in config["global"]:
            raise ValueError(f"全局配置缺少必要字段: {field}")

    return config


def load_history() -> Dict[str, List[Dict]]:
    """加载历史记录"""
    if not os.path.exists(HISTORY_FILE):
        return {}

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_history(history: Dict[str, List[Dict]]):
    """保存历史记录"""
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def generate_id(title: str, link: str) -> str:
    """生成唯一ID"""
    content = f"{title}|{link}"
    return hashlib.md5(content.encode("utf-8")).hexdigest()


def fetch_page(url: str) -> Optional[str]:
    """获取网页内容"""
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
            response.raise_for_status()
            # 自动检测编码
            encoding = response.apparent_encoding or response.encoding or 'utf-8'
            response.encoding = encoding
            return response.text
        except requests.RequestException as e:
            logging.warning(f"获取页面失败 (尝试 {attempt + 1}/{MAX_RETRIES}): {url} - {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_DELAY)
    return None


def parse_github_api(url: str) -> List[Dict[str, str]]:
    """解析GitHub API返回的JSON数据"""
    content = fetch_page(url)
    if not content:
        return []

    try:
        data = json.loads(content)
        items = []
        for item in data.get("items", data if isinstance(data, list) else []):
            items.append({
                "title": item.get("full_name", item.get("name", "")),
                "link": item.get("html_url", ""),
                "description": item.get("description", "")
            })
        return items
    except json.JSONDecodeError:
        logging.error(f"解析GitHub API失败: {url}")
        return []


def parse_html(html: str, selector: str, base_url: str = "") -> List[Dict[str, str]]:
    """解析HTML内容，提取标题和链接"""
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    elements = soup.select(selector)

    items = []
    for elem in elements:
        title = elem.get_text(strip=True)
        link = ""

        # 优先获取链接
        if elem.name == "a":
            link = elem.get("href", "")
        else:
            link_elem = elem.find("a")
            if link_elem:
                link = link_elem.get("href", "")

        # 处理相对链接
        if link and not link.startswith("http") and base_url:
            from urllib.parse import urlparse, urljoin
            link = urljoin(base_url, link)

        if title:
            items.append({"title": title, "link": link})

    return items


def filter_by_keyword(items: List[Dict[str, str]], keyword: str) -> List[Dict[str, str]]:
    """根据关键词过滤内容"""
    if not keyword:
        return items

    return [item for item in items if keyword in item["title"] or keyword in item.get("description", "")]


def detect_new_items(task_name: str, items: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """检测新增内容"""
    history = load_history()
    task_history = history.get(task_name, [])
    existing_ids = {generate_id(h["title"], h["link"]) for h in task_history}

    new_items = []
    for item in items:
        item_id = generate_id(item["title"], item["link"])
        if item_id not in existing_ids:
            new_items.append(item)

    return new_items


def save_to_history(task_name: str, items: List[Dict[str, str]]):
    """保存到历史记录"""
    history = load_history()

    if task_name not in history:
        history[task_name] = []

    for item in items:
        history[task_name].append({
            "title": item["title"],
            "link": item["link"],
            "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "push_time": ""
        })

    save_history(history)


def send_email(config: Dict, subject: str, content: str) -> bool:
    """发送邮件"""
    try:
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

        logging.info(f"邮件发送成功: {subject}")
        return True
    except Exception as e:
        logging.error(f"邮件发送失败: {e}")
        return False


def send_email_html(config: Dict, subject: str, html_content: str) -> bool:
    """发送HTML邮件"""
    try:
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

        # 添加纯文本版本
        text_content = "WebMonitor 监控更新通知，请使用支持HTML的邮件客户端查看详情。"
        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
            server.login(smtp_user, smtp_code)
            server.sendmail(smtp_user, recv_emails, msg.as_string())

        logging.info(f"邮件发送成功: {subject}")
        return True
    except Exception as e:
        logging.error(f"邮件发送失败: {e}")
        return False


def send_notification_email(config: Dict, task_name: str, task_count: int):
    """发送启动通知邮件"""
    subject = "【WebMonitor】监控系统启动通知"
    content = f"""WebMonitor监控系统已成功启动

当前监控 {task_count} 个任务
任务名称：{task_name}

后续将按配置频率采集并推送新增内容。

---
此邮件由WebMonitor自动发送"""
    send_email(config, subject, content)


def send_alert_email(config: Dict, task_name: str, error_type: str, error_msg: str):
    """发送告警邮件"""
    subject = f"【WebMonitor】告警通知 - {task_name}"
    content = f"""WebMonitor监控系统告警

任务名称：{task_name}
错误类型：{error_type}
错误信息：{error_msg}

请及时检查配置和网络环境。

---
此邮件由WebMonitor自动发送"""
    send_email(config, subject, content)


def send_update_email(config: Dict, task: Dict, new_items: List[Dict[str, str]]):
    """发送更新通知邮件"""
    subject = f"【WebMonitor监控通知】{task['name']} - 新增内容"

    items_text = ""
    for item in new_items:
        items_text += f"""
新增内容：{item['title']}
内容链接：{item['link']}
---"""

    content = f"""监控来源：{task['name']}
监控URL：{task['url']}
{items_text}

采集时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
推送时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---
此邮件由WebMonitor自动发送"""

    send_email(config, subject, content)


def execute_all_tasks(config: Dict):
    """执行所有任务并收集新增内容，合并发送一封邮件"""
    all_new_items = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for task in config["tasks"]:
        task_name = task["name"]
        url = task["url"]
        selector = task.get("selector", "")
        keyword = task.get("keyword", "")

        logging.info(f"开始执行任务: {task_name}")

        # 判断是否为GitHub API
        is_github_api = "api.github.com" in url

        # 获取网页内容
        if is_github_api:
            items = parse_github_api(url)
        else:
            html = fetch_page(url)
            if not html:
                send_alert_email(config["global"], task_name, "网页访问失败", f"无法获取页面内容: {url}")
                continue
            items = parse_html(html, selector, url)
            if not items and selector:
                send_alert_email(config["global"], task_name, "内容解析失败", f"CSS选择器未能提取到内容: {selector}")

        # 关键词过滤
        items = filter_by_keyword(items, keyword)

        # 检测新增内容
        new_items = detect_new_items(task_name, items)

        if new_items:
            logging.info(f"任务 {task_name} 发现 {len(new_items)} 条新内容")
            for item in new_items:
                all_new_items.append({
                    "task_name": task_name,
                    "url": url,
                    "title": item["title"],
                    "link": item["link"]
                })
            save_to_history(task_name, new_items)
        else:
            logging.info(f"任务 {task_name} 无新增内容")

    # 合并发送一封邮件
    if all_new_items:
        send_combined_email(config["global"], all_new_items)
    else:
        logging.info("所有任务无新增内容")


def send_combined_email(config: Dict, all_items: List[Dict]):
    """发送合并的更新通知邮件"""
    subject = "【WebMonitor】监控更新通知"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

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
.task-url { font-size: 12px; color: #999; margin-bottom: 8px; word-break: break-all; }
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

    for item in all_items:
        html_content += f"""<div class="task">
<div class="task-name">📌 {item['task_name']}</div>
<div class="task-url">监控地址：{item['url']}</div>
<div class="item">
<div class="item-title">{item['title']}</div>
<div class="item-link"><a href="{item['link']}" target="_blank">查看详情 →</a></div>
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

    send_email_html(config, subject, html_content)


def main():
    """主函数 - 单次运行模式，由 crontab 定时调用"""
    # 先设置控制台编码，解决 Windows 中文乱码
    setup_console_encoding()
    setup_logging()
    logging.info("=" * 50)
    logging.info("WebMonitor 监控系统启动")
    logging.info("=" * 50)

    try:
        config = load_config()
        logging.info(f"配置文件加载成功，共 {len(config['tasks'])} 个任务")

        # 执行所有任务并发送邮件
        execute_all_tasks(config)

        logging.info("本次执行完成")

    except FileNotFoundError as e:
        logging.error(f"配置文件错误: {e}")
    except ValueError as e:
        logging.error(f"配置验证失败: {e}")
    except Exception as e:
        logging.error(f"系统运行错误: {e}")
        try:
            config = load_config()
            send_alert_email(config["global"], "系统", "系统异常", str(e))
        except:
            pass


if __name__ == "__main__":
    main()