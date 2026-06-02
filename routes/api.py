"""
API接口路由蓝图（供AI Agent调用）
"""
import logging
import time
from flask import Blueprint, request
from config import Config, wecom
from services import DepartmentService, UserService, NotificationService
from utils import (
    success_response,
    error_response,
    wecom_error_response,
    require_api_key,
    handle_exceptions
)

logger = logging.getLogger(__name__)

api_bp = Blueprint('api', __name__, url_prefix='/api')


@api_bp.route('/health', methods=['GET'])
@handle_exceptions
def health_check():
    """健康检查接口"""
    # 检查配置是否有效
    Config.validate()

    # 检查Access Token是否可获取
    token = wecom.get_access_token()

    return success_response(
        message='服务运行正常',
        data={
            'status': 'healthy',
            'token_valid': bool(token)
        }
    )


@api_bp.route('/locations', methods=['GET'])
@require_api_key
@handle_exceptions
def get_locations():
    """获取所有可用的门店位置列表（供AI Agent查询）"""
    locations = DepartmentService.get_all_locations()
    return success_response(
        data={
            'locations': locations,
            'count': len(locations)
        }
    )


@api_bp.route('/public/locations', methods=['GET'])
@handle_exceptions
def get_public_locations():
    """获取所有可用的门店位置列表（公开接口，供前端动态刷新）"""
    locations = DepartmentService.get_all_locations()
    return success_response(
        data={
            'locations': locations,
            'count': len(locations),
            'timestamp': int(time.time())
        }
    )


@api_bp.route('/department/<location>', methods=['GET'])
@require_api_key
@handle_exceptions
def get_department(location):
    """根据location获取部门ID（供AI Agent查询）"""
    department_id = DepartmentService.get_department_id(location)

    if department_id is not None:
        return success_response(
            data={
                'location': location,
                'department_id': department_id
            }
        )
    else:
        return error_response(f'未找到匹配的部门: {location}', status_code=404)


@api_bp.route('/users', methods=['POST'])
@require_api_key
@handle_exceptions
def create_user_api():
    """
    创建企业微信用户（API接口） - 创建审批请求

    请求体（JSON）:
    {
        "name": "张三",
        "userid": "zhangsan",
        "email": "zhangsan@example.com",
        "location": "北京清河万象汇体验店",
        "mobile": "13800138000",
        "is_leader": 0  # 可选，0=否，1=是
    }

    返回：审批请求ID和状态
    """
    from database import Database

    # 获取JSON数据
    data = request.get_json()

    if not data:
        return error_response('请求体必须是JSON格式', status_code=400)

    name = data.get('name', '').strip()
    userid = data.get('userid', '').strip()
    email = data.get('email', '').strip()
    location = data.get('location', '').strip()
    mobile = data.get('mobile', '').strip()
    is_leader = int(data.get('is_leader', 0))  # 可选，默认为0

    # 验证用户数据
    is_valid, error_msg = UserService.validate_user_data(name, userid, email, location, mobile)
    if not is_valid:
        return error_response(error_msg, status_code=400)

    # 根据location获取department id
    department_id = DepartmentService.get_department_id(location)
    if department_id is None:
        return error_response(f'未找到匹配的部门ID，location: {location}', status_code=404)

    # 创建审批请求（而不是直接创建账号）
    request_id = Database.add_approval_request(
        userid=userid,
        name=name,
        email=email,
        mobile=mobile,
        location=location,
        department_id=department_id,
        is_leader=is_leader,
        request_type='create',
        created_by=f"API:{request.remote_addr}"
    )

    if request_id:
        logger.info(f"API创建审批请求成功: request_id={request_id}, userid={userid}, is_leader={is_leader}, caller_ip={request.remote_addr}")

        # 通知部门负责人
        notification_result = NotificationService.notify_department_leaders(
            department_id=department_id,
            applicant_name=name,
            applicant_userid=userid,
            location=location,
            request_id=request_id
        )

        if notification_result.get('success'):
            logger.info(f"✅ 已通知部门负责人: {notification_result.get('message')}")
        else:
            logger.warning(f"⚠️ 通知部门负责人失败: {notification_result.get('message')}")

        return success_response(
            message='账号创建请求已提交，等待管理员审批',
            data={
                'request_id': request_id,
                'userid': userid,
                'name': name,
                'email': email,
                'department_id': department_id,
                'location': location,
                'is_leader': is_leader,
                'approval_status': 'pending',
                'notification': notification_result
            },
            status_code=202  # 202 Accepted - 请求已接受，但尚未处理
        )
    else:
        logger.error(f"API创建审批请求失败: userid={userid}")
        return error_response('提交审批请求失败，请稍后重试', status_code=500)


@api_bp.route('/users/<userid>', methods=['PUT'])
@require_api_key
@handle_exceptions
def update_user_api(userid):
    """
    更新企业微信用户部门（API接口）

    请求体（JSON）:
    {
        "location": "北京清河万象汇体验店"
    }
    """
    # 获取JSON数据
    data = request.get_json()

    if not data:
        return error_response('请求体必须是JSON格式', status_code=400)

    location = data.get('location', '').strip()

    if not location:
        return error_response('location字段是必填的', status_code=400)

    # 根据location获取新的department id
    department_id = DepartmentService.get_department_id(location)
    if department_id is None:
        return error_response(f'未找到匹配的部门ID，location: {location}', status_code=404)

    # 直接调用企业微信API更新用户部门
    result = UserService.update_user(userid, department_id)

    if result.get('errcode') == 0:
        logger.info(f"API更新用户成功: userid={userid}, new_department={department_id}, caller_ip={request.remote_addr}")
        return success_response(
            message='用户部门更新成功',
            data={
                'userid': userid,
                'new_department_id': department_id,
                'location': location
            }
        )
    else:
        return wecom_error_response(result, '更新失败')
