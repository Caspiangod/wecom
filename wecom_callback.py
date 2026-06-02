"""
企业微信回调消息加解密和事件处理模块
"""
import base64
import hashlib
import logging
import struct
import xml.etree.ElementTree as ET
from Crypto.Cipher import AES

logger = logging.getLogger(__name__)


class WXBizMsgCrypt:
    """企业微信消息加解密类"""

    def __init__(self, token, encoding_aes_key, corp_id):
        """
        初始化加解密工具

        Args:
            token: 企业微信后台配置的Token
            encoding_aes_key: 企业微信后台配置的EncodingAESKey（43位字符）
            corp_id: 企业微信的CorpID
        """
        self.token = token
        self.corp_id = corp_id

        # EncodingAESKey 转换为 32字节的AES密钥
        self.aes_key = base64.b64decode(encoding_aes_key + "=")

        if len(self.aes_key) != 32:
            raise ValueError("EncodingAESKey 长度错误，应为43位字符")

    def verify_url(self, msg_signature, timestamp, nonce, echostr):
        """
        验证回调URL（企业微信后台配置时使用）

        Args:
            msg_signature: 企业微信加密签名
            timestamp: 时间戳
            nonce: 随机数
            echostr: 加密的随机字符串

        Returns:
            str: 解密后的echostr，验证失败返回None
        """
        try:
            # 验证签名
            signature = self._generate_signature(self.token, timestamp, nonce, echostr)

            if signature != msg_signature:
                logger.error(f"签名验证失败: expected={msg_signature}, actual={signature}")
                return None

            # 解密echostr
            decrypted = self._decrypt(echostr)
            return decrypted

        except Exception as e:
            logger.error(f"验证URL失败: {e}", exc_info=True)
            return None

    def decrypt_msg(self, msg_signature, timestamp, nonce, encrypt_msg):
        """
        解密回调消息

        Args:
            msg_signature: 企业微信加密签名
            timestamp: 时间戳
            nonce: 随机数
            encrypt_msg: 加密的消息体

        Returns:
            str: 解密后的XML消息，解密失败返回None
        """
        try:
            # 验证签名
            signature = self._generate_signature(self.token, timestamp, nonce, encrypt_msg)

            if signature != msg_signature:
                logger.error(f"消息签名验证失败: expected={msg_signature}, actual={signature}")
                return None

            # 解密消息
            decrypted = self._decrypt(encrypt_msg)
            return decrypted

        except Exception as e:
            logger.error(f"解密消息失败: {e}", exc_info=True)
            return None

    def _generate_signature(self, token, timestamp, nonce, encrypt_msg):
        """生成签名"""
        sort_list = [token, timestamp, nonce, encrypt_msg]
        sort_list.sort()
        sha = hashlib.sha1()
        sha.update("".join(sort_list).encode('utf-8'))
        return sha.hexdigest()

    def _decrypt(self, encrypt_msg):
        """AES解密"""
        try:
            # Base64解码
            cipher_text = base64.b64decode(encrypt_msg)

            # AES解密
            cipher = AES.new(self.aes_key, AES.MODE_CBC, self.aes_key[:16])
            decrypted = cipher.decrypt(cipher_text)

            # 去除补位字符
            pad = decrypted[-1]
            if isinstance(pad, str):
                pad = ord(pad)
            decrypted = decrypted[:-pad]

            # 解析内容：16字节随机字符串 + 4字节消息长度 + 消息内容 + CorpID
            content = decrypted[16:]  # 去掉16字节随机字符串
            xml_len = struct.unpack("!I", content[:4])[0]  # 消息长度（网络字节序）
            xml_content = content[4:xml_len + 4]  # 提取消息内容
            from_corp_id = content[xml_len + 4:].decode('utf-8', errors='replace')  # 提取CorpID

            # 调试日志
            logger.debug(f"解密调试: decrypted_len={len(decrypted)}, content_len={len(content)}, xml_len={xml_len}, corp_id_len={len(from_corp_id)}")

            # 验证CorpID
            if from_corp_id != self.corp_id:
                logger.error(f"CorpID不匹配: expected={self.corp_id}, actual={from_corp_id}")
                logger.error(f"解密细节: xml_len={xml_len}, content_len={len(content)}, from_corp_id_bytes={from_corp_id.encode('utf-8', errors='replace')[:50]}")
                return None

            return xml_content.decode('utf-8')

        except Exception as e:
            logger.error(f"AES解密失败: {e}", exc_info=True)
            return None


class CallbackHandler:
    """回调事件处理器"""

    def __init__(self):
        self.handlers = {}

    def register(self, event_type, handler):
        """注册事件处理函数"""
        self.handlers[event_type] = handler
        logger.info(f"注册回调处理器: {event_type}")

    def handle(self, event_type, event_data):
        """处理回调事件"""
        handler = self.handlers.get(event_type)

        if handler:
            try:
                handler(event_data)
                logger.info(f"回调事件处理成功: {event_type}")
            except Exception as e:
                logger.error(f"回调事件处理失败: {event_type}, error={e}", exc_info=True)
        else:
            logger.warning(f"未找到回调处理器: {event_type}")


def parse_callback_xml(xml_content):
    """
    解析回调消息XML

    Args:
        xml_content: XML字符串

    Returns:
        dict: 解析后的事件数据
    """
    try:
        root = ET.fromstring(xml_content)

        event_data = {}

        # 提取所有字段
        for child in root:
            event_data[child.tag] = child.text

        logger.debug(f"解析回调XML成功: {event_data}")
        return event_data

    except Exception as e:
        logger.error(f"解析回调XML失败: {e}", exc_info=True)
        return None


# ============ 事件处理函数 ============

def handle_create_user(event_data):
    """处理成员创建事件"""
    userid = event_data.get('UserID', '')
    name = event_data.get('Name', '')
    logger.info(f"📝 成员创建事件: UserID={userid}, Name={name}")
    # TODO: 在这里添加自定义业务逻辑


def handle_update_user(event_data):
    """处理成员更新事件"""
    userid = event_data.get('UserID', '')
    logger.info(f"✏️ 成员更新事件: UserID={userid}")
    # TODO: 在这里添加自定义业务逻辑


def handle_delete_user(event_data):
    """处理成员删除事件"""
    userid = event_data.get('UserID', '')
    logger.info(f"🗑️ 成员删除事件: UserID={userid}")
    # TODO: 在这里添加自定义业务逻辑


def handle_create_party(event_data):
    """处理部门创建事件"""
    party_id = event_data.get('Id', '')
    name = event_data.get('Name', '')
    logger.info(f"📁 部门创建事件: PartyID={party_id}, Name={name}")
    # TODO: 在这里添加自定义业务逻辑


def handle_update_party(event_data):
    """处理部门更新事件"""
    party_id = event_data.get('Id', '')
    logger.info(f"✏️ 部门更新事件: PartyID={party_id}")
    # TODO: 在这里添加自定义业务逻辑


def handle_delete_party(event_data):
    """处理部门删除事件"""
    party_id = event_data.get('Id', '')
    logger.info(f"🗑️ 部门删除事件: PartyID={party_id}")
    # TODO: 在这里添加自定义业务逻辑
