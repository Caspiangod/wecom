"""
路由蓝图包
"""
from .web import web_bp
from .api import api_bp
from .admin import admin_bp
from .callback import callback_bp

__all__ = ['web_bp', 'api_bp', 'admin_bp', 'callback_bp']
