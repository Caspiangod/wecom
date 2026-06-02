"""
企业微信配置管理模块
负责配置加载、Access Token管理和自动刷新
"""
import os
import time
import requests
import logging
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
# 先尝试从当前目录加载,如果不存在则从父目录加载
env_path = Path(__file__).parent / '.env'
if not env_path.exists():
    env_path = Path(__file__).parent.parent / '.env'
load_dotenv(env_path)

logger = logging.getLogger(__name__)


class WeCom:
    """企业微信配置类"""

    def __init__(self):
        self.corp_id = os.getenv('CORP_ID')
        self.corp_secret = os.getenv('CORP_SECRET')
        self.access_token = None
        self.token_expires_at = 0

        if not self.corp_id or not self.corp_secret:
            raise ValueError("缺少企业微信配置：CORP_ID 或 CORP_SECRET")

    def get_access_token(self):
        """
        获取Access Token，自动刷新过期的token
        企业微信的Access Token有效期为7200秒（2小时）
        """
        # 如果token还在有效期内，直接返回
        current_time = time.time()
        if self.access_token and current_time < self.token_expires_at:
            return self.access_token

        # 刷新token
        logger.info("正在刷新Access Token...")
        url = 'https://qyapi.weixin.qq.com/cgi-bin/gettoken'
        params = {
            'corpid': self.corp_id,
            'corpsecret': self.corp_secret
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                self.access_token = result['access_token']
                # 设置过期时间，提前5分钟刷新
                expires_in = result.get('expires_in', 7200)
                self.token_expires_at = current_time + expires_in - 300

                logger.info(f"Access Token刷新成功，有效期至: {time.ctime(self.token_expires_at)}")
                return self.access_token
            else:
                error_msg = f"获取Access Token失败: {result.get('errmsg', '未知错误')}"
                logger.error(error_msg)
                raise Exception(error_msg)

        except requests.RequestException as e:
            error_msg = f"请求Access Token时网络错误: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)


class Config:
    """应用配置类"""

    # Flask配置
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    FLASK_ENV = os.getenv('FLASK_ENV', 'development')
    FLASK_HOST = os.getenv('FLASK_HOST', '0.0.0.0')
    FLASK_PORT = int(os.getenv('FLASK_PORT', 5000))

    # Excel文件路径
    EXCEL_FILE = os.getenv('EXCEL_FILE', str(Path(__file__).parent.parent / '企业微信门店数据.xlsx'))
    # 门店表：工作表名（留空则读第一个工作表）；可填数字索引或表名
    EXCEL_SHEET_NAME = os.getenv('EXCEL_SHEET_NAME', '').strip()
    # Location 列名（默认 Location）
    EXCEL_LOCATION_COLUMN = os.getenv('EXCEL_LOCATION_COLUMN', 'Location').strip()
    # 部门 ID 列名（留空则自动识别：Department_ID / Address id 等）
    EXCEL_DEPARTMENT_ID_COLUMN = os.getenv('EXCEL_DEPARTMENT_ID_COLUMN', '').strip()

    # 日志配置
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE = os.getenv('LOG_FILE', str(Path(__file__).parent / 'logs' / 'app.log'))

    # API认证密钥
    API_KEY = os.getenv('API_KEY', '')

    # 管理后台账号密码
    ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin123456')

    # 企业微信回调配置
    CALLBACK_TOKEN = os.getenv('CALLBACK_TOKEN', '')
    CALLBACK_ENCODING_AES_KEY = os.getenv('CALLBACK_ENCODING_AES_KEY', '')

    # 企业微信应用消息配置
    AGENT_ID = os.getenv('AGENT_ID', '')
    APP_SECRET = os.getenv('APP_SECRET', '')
    APPROVAL_URL = os.getenv('APPROVAL_URL', 'http://127.0.0.1:5001/admin.html')

    @classmethod
    def validate(cls):
        """验证配置"""
        if not os.path.exists(cls.EXCEL_FILE):
            raise FileNotFoundError(f"Excel文件不存在: {cls.EXCEL_FILE}")

        # 确保日志目录存在
        log_dir = Path(cls.LOG_FILE).parent
        log_dir.mkdir(parents=True, exist_ok=True)

        if cls.FLASK_ENV == 'production' and not cls.API_KEY:
            logger.warning("⚠️  生产环境建议设置API_KEY用于API认证")

        return True


class WeComContact:
    """企业微信客户联系应用配置类"""

    def __init__(self):
        self.corp_id = os.getenv('CORP_ID')
        self.contact_secret = os.getenv('CONTACT_SECRET')
        self.access_token = None
        self.token_expires_at = 0

        if not self.corp_id:
            raise ValueError("缺少企业微信配置：CORP_ID")

        if not self.contact_secret:
            logger.warning("⚠️  未配置客户联系应用Secret (CONTACT_SECRET)，客户联系功能将不可用")

    def get_access_token(self):
        """
        获取客户联系应用的Access Token
        """
        if not self.contact_secret:
            raise Exception("未配置客户联系应用Secret")

        # 如果token还在有效期内，直接返回
        current_time = time.time()
        if self.access_token and current_time < self.token_expires_at:
            return self.access_token

        # 刷新token
        logger.info("正在刷新客户联系应用Access Token...")
        url = 'https://qyapi.weixin.qq.com/cgi-bin/gettoken'
        params = {
            'corpid': self.corp_id,
            'corpsecret': self.contact_secret
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                self.access_token = result['access_token']
                # 设置过期时间，提前5分钟刷新
                expires_in = result.get('expires_in', 7200)
                self.token_expires_at = current_time + expires_in - 300

                logger.info(f"客户联系应用Access Token刷新成功")
                return self.access_token
            else:
                error_msg = f"获取客户联系应用Access Token失败: {result.get('errmsg', '未知错误')}"
                logger.error(error_msg)
                raise Exception(error_msg)

        except requests.RequestException as e:
            error_msg = f"请求客户联系应用Access Token时网络错误: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)


class WeComApp:
    """企业微信应用消息配置类（用于发送审批通知）"""

    def __init__(self):
        self.corp_id = os.getenv('CORP_ID')
        self.agent_id = os.getenv('AGENT_ID')
        self.app_secret = os.getenv('APP_SECRET')
        self.access_token = None
        self.token_expires_at = 0

        if not self.corp_id:
            raise ValueError("缺少企业微信配置：CORP_ID")

        if not self.agent_id or not self.app_secret:
            logger.warning("⚠️  未配置应用消息配置 (AGENT_ID, APP_SECRET)，消息通知功能将不可用")

    def get_access_token(self):
        """
        获取应用的Access Token
        """
        if not self.app_secret or not self.agent_id:
            raise Exception("未配置应用消息配置")

        # 如果token还在有效期内，直接返回
        current_time = time.time()
        if self.access_token and current_time < self.token_expires_at:
            return self.access_token

        # 刷新token
        logger.info("正在刷新应用Access Token...")
        url = 'https://qyapi.weixin.qq.com/cgi-bin/gettoken'
        params = {
            'corpid': self.corp_id,
            'corpsecret': self.app_secret
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                self.access_token = result['access_token']
                # 设置过期时间，提前5分钟刷新
                expires_in = result.get('expires_in', 7200)
                self.token_expires_at = current_time + expires_in - 300

                logger.info(f"应用Access Token刷新成功")
                return self.access_token
            else:
                error_msg = f"获取应用Access Token失败: {result.get('errmsg', '未知错误')}"
                logger.error(error_msg)
                raise Exception(error_msg)

        except requests.RequestException as e:
            error_msg = f"请求应用Access Token时网络错误: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)


# 创建全局企业微信实例
wecom = WeCom()

# 创建客户联系应用实例
try:
    wecom_contact = WeComContact()
except Exception as e:
    logger.warning(f"客户联系应用初始化失败: {e}")
    wecom_contact = None

# 创建应用消息实例
try:
    wecom_app = WeComApp()
except Exception as e:
    logger.warning(f"应用消息初始化失败: {e}")
    wecom_app = None
