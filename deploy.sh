#!/bin/bash
# 企业微信账号管理系统 - 一键部署脚本
# 使用方法: ./deploy.sh [server-ip] [username]

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 打印带颜色的信息
print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# 检查参数
if [ $# -lt 2 ]; then
    print_error "使用方法: ./deploy.sh [server-ip] [username]"
    echo "示例: ./deploy.sh 192.168.1.100 ubuntu"
    exit 1
fi

SERVER_IP=$1
USERNAME=$2
REMOTE_DIR="/opt/wecom/account_create"

print_info "🚀 开始部署到服务器: $USERNAME@$SERVER_IP"

# 1. 打包代码
print_info "📦 打包应用代码..."
tar -czf /tmp/wecom_deploy.tar.gz \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='logs/*.log' \
    --exclude='.git' \
    --exclude='venv' \
    -C "$(pwd)" \
    app_v2.py \
    config.py \
    database.py \
    services.py \
    wecom_callback.py \
    gunicorn_config.py \
    requirements.txt \
    .env \
    routes \
    templates \
    utils \
    logs/users.db 2>/dev/null || true

print_success "代码打包完成"

# 2. 上传到服务器
print_info "📤 上传代码到服务器..."
scp /tmp/wecom_deploy.tar.gz $USERNAME@$SERVER_IP:/tmp/
print_success "上传完成"

# 3. 在服务器上执行部署
print_info "🔧 在服务器上执行部署..."
ssh $USERNAME@$SERVER_IP << 'ENDSSH'
    set -e

    # 颜色定义
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    BLUE='\033[0;34m'
    NC='\033[0m'

    echo -e "${BLUE}ℹ️  创建应用目录...${NC}"
    sudo mkdir -p /opt/wecom
    sudo chown -R $USER:$USER /opt/wecom 2>/dev/null || true

    # 备份旧版本
    if [ -d "/opt/wecom/account_create" ]; then
        BACKUP_DIR="/opt/wecom/account_create.backup.$(date +%Y%m%d_%H%M%S)"
        echo -e "${YELLOW}⚠️  备份当前版本到: $BACKUP_DIR${NC}"
        cp -r /opt/wecom/account_create $BACKUP_DIR
    fi

    # 解压新代码
    echo -e "${BLUE}ℹ️  解压新代码...${NC}"
    mkdir -p /opt/wecom/account_create
    cd /opt/wecom/account_create
    tar -xzf /tmp/wecom_deploy.tar.gz

    # 创建必要的目录
    mkdir -p logs ssl

    # 创建虚拟环境（如果不存在）
    if [ ! -d "venv" ]; then
        echo -e "${BLUE}ℹ️  创建Python虚拟环境...${NC}"
        python3 -m venv venv
    fi

    # 激活虚拟环境并安装依赖
    echo -e "${BLUE}ℹ️  安装Python依赖...${NC}"
    source venv/bin/activate
    pip install --upgrade pip -q
    pip install -r requirements.txt -q

    # 检查 systemd 服务
    if [ ! -f "/etc/systemd/system/wecom.service" ]; then
        echo -e "${YELLOW}⚠️  首次部署，需要手动配置 systemd 服务${NC}"
        echo -e "${YELLOW}   请参考 DEPLOYMENT.md 中的步骤 9${NC}"
    else
        # 重启服务
        echo -e "${BLUE}ℹ️  重启服务...${NC}"
        sudo systemctl restart wecom
        sleep 2

        if sudo systemctl is-active --quiet wecom; then
            echo -e "${GREEN}✅ 服务启动成功${NC}"
        else
            echo -e "${RED}❌ 服务启动失败，请检查日志${NC}"
            exit 1
        fi
    fi

    echo -e "${GREEN}🎉 部署完成！${NC}"
ENDSSH

print_success "🎉 部署完成！"
print_info "访问: http://$SERVER_IP"
print_info "管理后台: http://$SERVER_IP/admin"

# 清理临时文件
rm -f /tmp/wecom_deploy.tar.gz

print_success "✨ 全部完成！"
