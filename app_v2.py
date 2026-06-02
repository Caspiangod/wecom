"""
企业微信账号自动创建应用 V2（优化版）
支持Web表单和API接口两种方式
"""
import sys
import ssl
import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler
from flask import Flask, jsonify
from config import Config

# 创建Flask应用
app = Flask(__name__)
app.config.from_object(Config)

# 禁用模板缓存（开发环境）
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0


def setup_logging():
    """配置应用日志"""
    log_formatter = logging.Formatter(
        '[%(asctime)s] %(levelname)s in %(module)s: %(message)s'
    )

    # 文件日志处理器（轮转日志，每个文件最大10MB，保留10个文件）
    file_handler = RotatingFileHandler(
        Config.LOG_FILE,
        maxBytes=10 * 1024 * 1024,
        backupCount=10,
        encoding='utf-8'
    )
    file_handler.setFormatter(log_formatter)
    file_handler.setLevel(getattr(logging, Config.LOG_LEVEL))

    # 控制台日志处理器
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(log_formatter)
    console_handler.setLevel(logging.INFO)

    # 配置根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # 配置应用日志记录器
    app.logger.addHandler(file_handler)
    app.logger.addHandler(console_handler)
    app.logger.setLevel(getattr(logging, Config.LOG_LEVEL))


# 初始化日志
setup_logging()
logger = logging.getLogger(__name__)


def register_blueprints():
    """注册所有蓝图"""
    from routes import web_bp, api_bp, admin_bp, callback_bp

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(callback_bp)

    logger.info("✅ 所有路由蓝图注册完成")


def register_error_handlers():
    """注册错误处理器"""
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({
            'success': False,
            'message': '请求的资源不存在'
        }), 404

    @app.errorhandler(500)
    def internal_error(e):
        logger.error(f"服务器内部错误: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'message': '服务器内部错误'
        }), 500


# 注册蓝图和错误处理器
register_blueprints()
register_error_handlers()


if __name__ == '__main__':
    try:
        # 验证配置
        Config.validate()
        logger.info("✅ 配置验证通过")

        # 检查是否启用 SSL（开发环境）
        ssl_context = None
        if '--ssl' in sys.argv or '--https' in sys.argv:
            cert_file = Path(__file__).parent / 'ssl' / 'cert.pem'
            key_file = Path(__file__).parent / 'ssl' / 'key.pem'

            if cert_file.exists() and key_file.exists():
                ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ssl_context.load_cert_chain(cert_file, key_file)
                logger.info("✅ SSL 已启用（开发模式）")
            else:
                logger.error("❌ SSL 证书文件不存在，请先运行 setup-selfsigned-cert.sh")
                logger.error(f"   需要的文件: {cert_file}, {key_file}")
                sys.exit(1)

        # 启动应用
        protocol = "https" if ssl_context else "http"
        logger.info(f"🚀 应用启动: {protocol}://{Config.FLASK_HOST}:{Config.FLASK_PORT}")

        if Config.FLASK_ENV == 'production':
            logger.warning("⚠️  生产环境请使用 Gunicorn + Nginx，不要直接运行此脚本")
            logger.warning("   启动命令: gunicorn -c gunicorn_config.py app_v2:app")

        app.run(
            debug=(Config.FLASK_ENV == 'development'),
            host=Config.FLASK_HOST,
            port=Config.FLASK_PORT,
            ssl_context=ssl_context
        )
    except Exception as e:
        logger.error(f"❌ 应用启动失败: {e}", exc_info=True)
        raise
