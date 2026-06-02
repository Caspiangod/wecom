# 企业微信账号管理系统

Tesla风格的企业微信账号创建和管理系统，支持审批流程和通知功能。

## 项目结构

```
.
├── app_v2.py              # Flask应用主文件
├── config.py              # 配置文件
├── database.py            # 数据库操作
├── services.py            # 业务逻辑层
├── wecom_callback.py      # 企业微信回调处理
├── gunicorn_config.py     # Gunicorn配置
├── requirements.txt       # Python依赖
├── .env                   # 环境变量配置
├── routes/                # 路由模块
│   ├── __init__.py
│   ├── admin.py          # 管理后台路由
│   ├── api.py            # API接口
│   ├── callback.py       # 回调路由
│   └── web.py            # Web表单路由
├── templates/             # HTML模板
│   ├── admin.html        # 管理后台页面
│   └── index.html        # 主页面
├── utils/                 # 工具类
│   ├── __init__.py
│   ├── decorators.py     # 装饰器
│   ├── excel_helper.py   # Excel处理
│   └── response.py       # 响应工具
├── logs/                  # 日志目录
│   └── users.db          # 数据库文件
└── ssl/                   # SSL证书（可选）
    ├── cert.pem	
    └── key.pem
```

## 主要功能

- ✅ 账号创建（需审批）
- ✅ 账号更新
- ✅ 审批管理
- ✅ 通知功能
- ✅ 操作记录
- ✅ 统计报表
- ✅ Tesla风格UI

## 技术栈

- **后端**: Flask + Python 3.9+
- **数据库**: SQLite
- **前端**: HTML5 + CSS3 + JavaScript
- **API**: 企业微信SDK (wechatpy)
- **生产环境**: Gunicorn + Nginx

## 快速开始

详见 `DEPLOYMENT.md` 部署指南
