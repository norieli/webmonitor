# WebMonitor - 网页监控推送系统

开源免费、极简轻量化的定时网页监控与邮件通知工具。

## 功能特性

- 多任务支持：同时监控多个不同的网页
- 定时采集：支持 Cron 表达式配置采集频率
- 智能去重：自动识别新增内容，避免重复推送
- 邮件通知：通过 SMTP 发送监控通知
- 简单配置：纯配置文件驱动，无需修改代码

## 环境要求

- Python 3.8+
- 依赖包：requests, beautifulsoup4
- 系统：Linux/macOS/Windows
- 定时任务：crontab（Linux/macOS）或任务计划程序（Windows）

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置监控任务

编辑 `config.json` 文件，配置邮箱和监控任务：

```json
{
  "global": {
    "smtp_server": "smtp.qq.com",
    "smtp_port": 465,
    "smtp_user": "your_email@qq.com",
    "smtp_code": "your_smtp_auth_code",
    "recv_emails": "recipient@example.com"
  },
  "tasks": [
    {
      "name": "XX学校招生公告",
      "url": "https://example.com/zsxx",
      "selector": ".news-list a",
      "keyword": "招生"
    }
  ]
}
```

### 3. 运行程序

#### Linux/macOS（使用 crontab）

```bash
# 编辑 crontab
crontab -e

# 添加定时任务（每30分钟执行一次）
*/30 * * * * cd /path/to/webMonitor && /usr/bin/python3 webmonitor.py >> /path/to/webMonitor/cron.log 2>&1
```

#### Windows（使用任务计划程序）

1. 打开"任务计划程序"
2. 创建基本任务 → 设置触发器（按需）→ 操作"启动程序"
3. 程序路径填写：`python.exe 完整路径\webmonitor.py`

### 4. 测试运行

```bash
python webmonitor.py
```

## 配置说明

### 邮箱配置

| 参数 | 说明 | 示例 |
|------|------|------|
| smtp_server | SMTP 服务器地址 | smtp.qq.com |
| smtp_port | SMTP 端口 | 465 |
| smtp_user | 发送方邮箱 | 123456@qq.com |
| smtp_code | SMTP 授权码 | xxxxxxxxxxxx |
| recv_emails | 接收方邮箱(多个用逗号分隔) | a@b.com,c@d.com |

### 任务配置

| 参数 | 说明 | 示例 |
|------|------|------|
| name | 任务名称 | 招生公告 |
| url | 监控目标URL | https://xxx.com/news |
| selector | CSS选择器(提取标题和链接) | .news-list a |
| keyword | 关键词过滤(可选) | 招生 |

### Crontab 定时配置

在 crontab 中配置采集频率：

| 表达式 | 含义 |
|--------|------|
| */10 * * * * | 每10分钟 |
| */30 * * * * | 每30分钟 |
| 0 9 * * * | 每天早上9点 |
| 0 20 * * * | 每天晚上8点 |

## 获取 CSS 选择器

1. 在浏览器中打开目标网页
2. 右键点击要监控的元素，选择"检查"
3. 在开发者工具中右键复制元素的 CSS 选择器

## 开启 SMTP 授权码

- **QQ邮箱**: 设置 → 账户 → 开启 SMTP 服务
- **163邮箱**: 设置 → POP3/SMTP → 开启
- **Outlook**: 设置 → 邮件 → 同步邮件

## 注意事项

- 建议采集间隔不低于 5 分钟，避免被目标网站封禁
- 首次运行建议先测试配置是否正确
- 确保发送方邮箱已开启 SMTP 服务