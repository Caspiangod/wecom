"""
通用装饰器模块
"""
import logging
from functools import wraps
from flask import request, session
from config import Config
from .response import error_response

logger = logging.getLogger(__name__)


def require_api_key(f):
    """API密钥认证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # 如果没有设置API_KEY，跳过认证
        if not Config.API_KEY:
            return f(*args, **kwargs)

        # 从请求头或查询参数获取API密钥
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')

        if not api_key or api_key != Config.API_KEY:
            logger.warning(f"API认证失败: IP={request.remote_addr}")
            return error_response('API认证失败', status_code=401)

        return f(*args, **kwargs)

    return decorated_function


def require_login(f):
    """登录认证装饰器（用于保护管理后台功能）"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            logger.warning(f"未登录访问受保护资源: IP={request.remote_addr}")
            return error_response('未登录，请先登录', status_code=401)

        return f(*args, **kwargs)

    return decorated_function


def handle_exceptions(f):
    """统一异常处理装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            logger.error(f"{f.__name__} 错误: {e}", exc_info=True)
            return error_response(f'系统错误: {str(e)}', status_code=500)

    return decorated_function


def log_operation(operation_type='unknown'):
    """操作日志记录装饰器"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            logger.info(f"[{operation_type}] 操作开始 - IP: {request.remote_addr}, "
                       f"用户: {session.get('username', 'anonymous')}")
            result = f(*args, **kwargs)
            logger.info(f"[{operation_type}] 操作完成")
            return result
        return decorated_function
    return decorator
