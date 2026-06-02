"""
Gunicorn 生产环境配置文件
"""
import multiprocessing
import os

# 绑定地址和端口
# 与 DEPLOYMENT.md 中 Nginx proxy_pass 端口保持一致
bind = "127.0.0.1:5001"

# 工作进程数（建议CPU核心数 * 2 + 1）
workers = multiprocessing.cpu_count() * 2 + 1

# 工作模式（sync, gevent, eventlet）
worker_class = "sync"

# 每个worker的线程数
threads = 2

# 超时时间（秒）
timeout = 120

# 保持连接时间（秒）
keepalive = 5

# 日志配置
accesslog = "logs/gunicorn_access.log"
errorlog = "logs/gunicorn_error.log"
loglevel = "info"

# 进程命名
proc_name = "wecom_account_create"

# 守护进程（设为False，由systemd管理）
daemon = False

# 优雅重启超时
graceful_timeout = 30

# 预加载应用（提高性能）
preload_app = True

# PID文件
pidfile = "logs/gunicorn.pid"
