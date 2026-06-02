"""
企业微信回调路由蓝图
"""
import logging
import xml.etree.ElementTree as ET
from flask import Blueprint, request
from config import Config, wecom
from wecom_callback import (
    WXBizMsgCrypt, CallbackHandler, parse_callback_xml,
    handle_create_user, handle_update_user, handle_delete_user,
    handle_create_party, handle_update_party, handle_delete_party
)
from utils import error_response

logger = logging.getLogger(__name__)

callback_bp = Blueprint('callback', __name__, url_prefix='/api')

# 初始化企业微信回调处理器
callback_handler = CallbackHandler()
callback_handler.register('create_user', handle_create_user)
callback_handler.register('update_user', handle_update_user)
callback_handler.register('delete_user', handle_delete_user)
callback_handler.register('create_party', handle_create_party)
callback_handler.register('update_party', handle_update_party)
callback_handler.register('delete_party', handle_delete_party)

# 初始化消息加解密
wx_crypt = None
if Config.CALLBACK_TOKEN and Config.CALLBACK_ENCODING_AES_KEY:
    try:
        wx_crypt = WXBizMsgCrypt(
            Config.CALLBACK_TOKEN,
            Config.CALLBACK_ENCODING_AES_KEY,
            wecom.corp_id
        )
        logger.info("✅ 企业微信回调加解密初始化成功")
    except Exception as e:
        logger.warning(f"⚠️  企业微信回调加解密初始化失败: {e}")
else:
    logger.info("ℹ️  未配置企业微信回调参数，回调功能未启用")


@callback_bp.route('/wecom_callback/contacts', methods=['GET', 'POST'])
def wecom_callback():
    """
    企业微信回调接口 - 通讯录变更回调
    完整URL: https://community-api.tesla.cn/api/wecom_callback/contacts
    用于接收企业微信通讯录变更、消息等回调事件

    GET请求：验证URL（企业微信后台配置时使用）
    POST请求：接收回调事件
    """
    try:
        if not wx_crypt:
            return error_response(
                '回调功能未配置，请在.env中设置CALLBACK_TOKEN和CALLBACK_ENCODING_AES_KEY',
                status_code=500
            )

        # 获取请求参数
        msg_signature = request.args.get('msg_signature', '')
        timestamp = request.args.get('timestamp', '')
        nonce = request.args.get('nonce', '')

        if request.method == 'GET':
            # URL验证（企业微信后台配置回调URL时）
            echostr = request.args.get('echostr', '')

            logger.info(f"收到回调URL验证请求: signature={msg_signature}")

            # 验证并返回echostr
            decrypted_echostr = wx_crypt.verify_url(msg_signature, timestamp, nonce, echostr)

            if decrypted_echostr:
                logger.info("✅ 回调URL验证成功")
                return decrypted_echostr
            else:
                logger.error("❌ 回调URL验证失败")
                return "signature verification failed", 403

        elif request.method == 'POST':
            # 接收回调事件
            req_data = request.data.decode('utf-8')

            logger.info(f"收到回调消息: signature={msg_signature}")

            # 解析加密的XML
            root = ET.fromstring(req_data)
            encrypt_msg = root.find('Encrypt').text

            # 解密消息
            decrypted_msg = wx_crypt.decrypt_msg(msg_signature, timestamp, nonce, encrypt_msg)

            if not decrypted_msg:
                logger.error("❌ 回调消息解密失败")
                return "decrypt failed", 403

            # 解析解密后的XML
            event_data = parse_callback_xml(decrypted_msg)

            if not event_data:
                logger.error("❌ 回调消息解析失败")
                return "parse failed", 400

            logger.info(f"✅ 回调消息解析成功: {event_data}")

            # 处理不同类型的回调事件
            change_type = event_data.get('ChangeType', '')

            # 成员变更事件
            if change_type == 'create_user':
                callback_handler.handle('create_user', event_data)
            elif change_type == 'update_user':
                callback_handler.handle('update_user', event_data)
            elif change_type == 'delete_user':
                callback_handler.handle('delete_user', event_data)
            # 部门变更事件
            elif change_type == 'create_party':
                callback_handler.handle('create_party', event_data)
            elif change_type == 'update_party':
                callback_handler.handle('update_party', event_data)
            elif change_type == 'delete_party':
                callback_handler.handle('delete_party', event_data)
            else:
                logger.warning(f"⚠️  未知的回调事件类型: {change_type}")

            # 返回成功响应（企业微信要求）
            return "success"

    except Exception as e:
        logger.error(f"处理回调请求失败: {e}", exc_info=True)
        return error_response(f'处理失败: {str(e)}', status_code=500)
