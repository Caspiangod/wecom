# 服务器部署指南

本文档说明如何在生产服务器上部署企业微信账号管理系统。

---

## 📋 前置要求

### 服务器环境
- **操作系统**: Ubuntu 20.04+ / CentOS 7+
- **Python**: 3.9 或更高版本
- **内存**: 至少 1GB
- **磁盘**: 至少 2GB 可用空间

### 需要准备的信息
- 服务器IP地址
- SSH登录凭证
- 域名（如果使用HTTPS）
- 企业微信应用配置信息

---

## 🚀 部署步骤

### 1. 连接到服务器

```bash
ssh root@your-server-ip
# 或使用你的用户名
ssh username@your-server-ip
```

### 2. 安装系统依赖

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv nginx git
```

**CentOS/RHEL:**
```bash
sudo yum update -y
sudo yum install -y python3 python3-pip nginx git
```

### 3. 创建应用目录

```bash
# 创建应用目录
sudo mkdir -p /opt/wecom
cd /opt/wecom

# 设置权限（如果需要）
sudo chown -R $USER:$USER /opt/wecom
```

### 4. 上传代码到服务器

**方法1: 使用 Git（推荐）**
```bash
cd /opt/wecom
git clone <your-git-repository>
cd account_create
```

**方法2: 使用 SCP 上传**
```bash
# 在本地电脑执行（Mac/Linux）
cd /Users/haoqu/wecom
tar -czf account_create.tar.gz account_create/
scp account_create.tar.gz username@your-server-ip:/tmp/

# 在服务器上解压
ssh username@your-server-ip
cd /opt/wecom
tar -xzf /tmp/account_create.tar.gz
cd account_create
```

**方法3: 使用 rsync（推荐）**
```bash
# 在本地电脑执行
rsync -avz --exclude '__pycache__' \
           --exclude '*.pyc' \
           --exclude 'logs/*.log' \
           /Users/haoqu/wecom/account_create/ \
           username@your-server-ip:/opt/wecom/account_create/
```

### 5. 创建 Python 虚拟环境

```bash
cd /opt/wecom/account_create

# 创建虚拟环境
python3 -m venv venv

# 激活虚拟环境
source venv/bin/activate

# 升级 pip
pip install --upgrade pip
```

### 6. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 7. 配置环境变量

```bash
# 编辑 .env 文件
nano .env
```

确保以下配置正确：
```bash
# Flask配置
FLASK_ENV=production
FLASK_HOST=0.0.0.0
FLASK_PORT=5001

# 企业微信配置
CORP_ID=your_corp_id
SECRET=your_secret
AGENT_ID=your_agent_id

# 数据库配置
DATABASE_PATH=logs/users.db

# 日志配置
LOG_FILE=logs/app.log
LOG_LEVEL=INFO

# 管理员账号
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your_secure_password_here
```

**⚠️ 重要**: 生产环境必须修改默认密码！

### 8. 初始化数据库

```bash
# 确保虚拟环境已激活
source venv/bin/activate

# 运行应用初始化数据库
python app_v2.py &
sleep 3
pkill -f app_v2.py

# 检查数据库是否创建
ls -la logs/users.db
```

### 9. 创建 Systemd 服务

```bash
sudo nano /etc/systemd/system/wecom.service
```

添加以下内容：
```ini
[Unit]
Description=WeCom Account Management System
After=network.target

[Service]
Type=notify
User=www-data
Group=www-data
WorkingDirectory=/opt/wecom/account_create
Environment="PATH=/opt/wecom/account_create/venv/bin"
ExecStart=/opt/wecom/account_create/venv/bin/gunicorn -c gunicorn_config.py app_v2:app
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 10. 配置 Nginx

```bash
sudo nano /etc/nginx/sites-available/wecom
```

添加以下配置：
```nginx
server {
    listen 80;
    server_name your-domain.com;  # 修改为你的域名或IP

    # 访问日志
    access_log /var/log/nginx/wecom_access.log;
    error_log /var/log/nginx/wecom_error.log;

    # 代理到 Gunicorn
    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 超时设置
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # 静态文件（如果有）
    location /static {
        alias /opt/wecom/account_create/static;
        expires 30d;
    }
}
```

启用站点：
```bash
sudo ln -s /etc/nginx/sites-available/wecom /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

### 11. 启动服务

```bash
# 重新加载 systemd
sudo systemctl daemon-reload

# 启动服务
sudo systemctl start wecom

# 设置开机自启
sudo systemctl enable wecom

# 检查服务状态
sudo systemctl status wecom
```

### 12. 验证部署

```bash
# 检查应用是否运行
curl http://localhost:5001

# 检查 Nginx 代理
curl http://localhost

# 查看日志
sudo journalctl -u wecom -f
tail -f /opt/wecom/account_create/logs/app.log
```

---

## 🔄 更新代码

### 方法1: Git Pull（推荐）

```bash
cd /opt/wecom/account_create

# 拉取最新代码
git pull origin main

# 安装新依赖（如果有）
source venv/bin/activate
pip install -r requirements.txt

# 重启服务
sudo systemctl restart wecom
```

### 方法2: 手动上传更新

**步骤1: 在本地打包**
```bash
cd /Users/haoqu/wecom/account_create
tar -czf update.tar.gz \
    app_v2.py \
    config.py \
    database.py \
    services.py \
    wecom_callback.py \
    gunicorn_config.py \
    routes/ \
    templates/ \
    utils/ \
    requirements.txt
```

**步骤2: 上传到服务器**
```bash
scp update.tar.gz username@your-server-ip:/tmp/
```

**步骤3: 在服务器上解压和重启**
```bash
ssh username@your-server-ip

# 停止服务
sudo systemctl stop wecom

# 备份当前代码
cd /opt/wecom
cp -r account_create account_create.backup.$(date +%Y%m%d_%H%M%S)

# 解压新代码
cd /opt/wecom/account_create
tar -xzf /tmp/update.tar.gz

# 安装新依赖
source venv/bin/activate
pip install -r requirements.txt

# 启动服务
sudo systemctl start wecom

# 检查状态
sudo systemctl status wecom
```

### 方法3: 使用更新脚本

创建更新脚本：
```bash
nano /opt/wecom/update.sh
```

添加以下内容：
```bash
#!/bin/bash
set -e

echo "🔄 开始更新企业微信账号管理系统..."

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 切换到应用目录
cd /opt/wecom/account_create

# 备份当前代码
BACKUP_DIR="../account_create.backup.$(date +%Y%m%d_%H%M%S)"
echo -e "${YELLOW}📦 备份当前代码到: $BACKUP_DIR${NC}"
cp -r . $BACKUP_DIR

# 拉取最新代码（如果使用Git）
if [ -d ".git" ]; then
    echo -e "${YELLOW}⬇️  拉取最新代码...${NC}"
    git pull origin main
else
    echo -e "${YELLOW}⚠️  未检测到Git仓库，跳过拉取${NC}"
fi

# 激活虚拟环境
echo -e "${YELLOW}🐍 激活Python虚拟环境...${NC}"
source venv/bin/activate

# 安装/更新依赖
echo -e "${YELLOW}📦 安装Python依赖...${NC}"
pip install -r requirements.txt

# 重启服务
echo -e "${YELLOW}🔄 重启服务...${NC}"
sudo systemctl restart wecom

# 等待服务启动
sleep 3

# 检查服务状态
if sudo systemctl is-active --quiet wecom; then
    echo -e "${GREEN}✅ 更新成功！服务已重启${NC}"
    echo -e "${GREEN}📊 服务状态:${NC}"
    sudo systemctl status wecom --no-pager -l
else
    echo -e "${RED}❌ 服务启动失败！正在回滚...${NC}"

    # 回滚
    sudo systemctl stop wecom
    rm -rf /opt/wecom/account_create
    mv $BACKUP_DIR /opt/wecom/account_create
    sudo systemctl start wecom

    echo -e "${RED}已回滚到之前的版本${NC}"
    exit 1
fi

echo -e "${GREEN}🎉 更新完成！${NC}"
```

设置执行权限：
```bash
chmod +x /opt/wecom/update.sh
```

使用方法：
```bash
sudo /opt/wecom/update.sh
```

---

## 🔒 HTTPS 配置（可选但推荐）

### 使用 Let's Encrypt 免费证书

```bash
# 安装 Certbot
sudo apt install certbot python3-certbot-nginx  # Ubuntu
# 或
sudo yum install certbot python3-certbot-nginx  # CentOS

# 获取证书并自动配置 Nginx
sudo certbot --nginx -d your-domain.com

# 测试自动续期
sudo certbot renew --dry-run
```

---

## 📊 监控和日志

### 查看应用日志
```bash
# 应用日志
tail -f /opt/wecom/account_create/logs/app.log

# Systemd日志
sudo journalctl -u wecom -f

# Nginx日志
tail -f /var/log/nginx/wecom_access.log
tail -f /var/log/nginx/wecom_error.log
```

### 性能监控
```bash
# 查看进程资源使用
top -p $(pgrep -f gunicorn)

# 查看端口监听
sudo netstat -tlnp | grep 5001
```

---

## 🛠️ 故障排查

### 服务无法启动
```bash
# 查看详细日志
sudo journalctl -u wecom -n 50 --no-pager

# 检查配置文件
sudo systemctl status wecom

# 手动启动测试
cd /opt/wecom/account_create
source venv/bin/activate
python app_v2.py
```

### 数据库问题
```bash
# 检查数据库文件权限
ls -la /opt/wecom/account_create/logs/users.db

# 备份数据库
cp logs/users.db logs/users.db.backup.$(date +%Y%m%d)
```

### Nginx 502 错误
```bash
# 检查 Gunicorn 是否运行
sudo systemctl status wecom

# 检查端口是否监听
sudo netstat -tlnp | grep 5001

# 重启服务
sudo systemctl restart wecom
sudo systemctl restart nginx
```

---

## 🔐 安全建议

1. **修改默认密码**: 必须在 `.env` 中修改 `ADMIN_PASSWORD`
2. **使用 HTTPS**: 生产环境必须启用 HTTPS
3. **防火墙配置**: 只开放必要的端口（80, 443）
4. **定期备份**: 定期备份数据库文件
5. **更新系统**: 定期更新系统和依赖包
6. **日志轮转**: 配置日志轮转防止磁盘占满

---

## 📝 常用命令速查

```bash
# 启动服务
sudo systemctl start wecom

# 停止服务
sudo systemctl stop wecom

# 重启服务
sudo systemctl restart wecom

# 查看状态
sudo systemctl status wecom

# 查看日志
sudo journalctl -u wecom -f

# 重载 Nginx 配置
sudo nginx -t && sudo systemctl reload nginx

# 更新代码（使用脚本）
sudo /opt/wecom/update.sh
```

---

## 📞 技术支持

如遇问题，请检查：
1. 应用日志: `/opt/wecom/account_create/logs/app.log`
2. Systemd日志: `sudo journalctl -u wecom`
3. Nginx日志: `/var/log/nginx/wecom_error.log`

---

**部署完成！🎉**

访问: `http://your-domain.com` 或 `http://your-server-ip`
