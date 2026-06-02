"""
Web表单路由蓝图
"""
import logging
from flask import Blueprint, render_template, request
from services import DepartmentService, UserService, NotificationService
from database import Database
from utils import success_response, error_response, handle_exceptions

logger = logging.getLogger(__name__)

web_bp = Blueprint('web', __name__)


@web_bp.route('/')
@handle_exceptions
def index():
    """显示表单页面"""
    locations = DepartmentService.get_all_locations()
    return render_template('index.html', locations=locations)


@web_bp.route('/admin')
@handle_exceptions
def admin():
    """显示管理后台页面"""
    return render_template('admin.html')


@web_bp.route('/create_user', methods=['POST'])
@handle_exceptions
def create_user_form():
    """处理Web表单提交的用户创建请求（创建审批请求）"""
    # 获取表单数据
    name = request.form.get('name', '').strip()
    userid = request.form.get('userid', '').strip()
    email = request.form.get('email', '').strip()
    location = request.form.get('location', '').strip()
    mobile = request.form.get('mobile', '').strip()
    is_leader = 1 if request.form.get('is_leader') == 'on' else 0  # 复选框

    # 验证用户数据
    is_valid, error_msg = UserService.validate_user_data(name, userid, email, location, mobile)
    if not is_valid:
        return error_response(error_msg)

    # 根据location获取department id
    department_id = DepartmentService.get_department_id(location)
    if department_id is None:
        return error_response(f'未找到匹配的部门ID，location: {location}')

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
        created_by=request.remote_addr
    )

    if request_id:
        logger.info(f"创建审批请求成功: request_id={request_id}, userid={userid}, is_leader={is_leader}, requester={request.remote_addr}")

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
            notification_msg = f"，{notification_result.get('message')}"
        else:
            logger.warning(f"⚠️ 通知部门负责人失败: {notification_result.get('message')}")
            notification_msg = ""

        return success_response(
            message=f'✅ 账号创建请求已提交，等待管理员审批{notification_msg}',
            data={
                'request_id': request_id,
                'userid': userid,
                'name': name,
                'department_id': department_id,
                'is_leader': is_leader,
                'status': 'pending',
                'notification': notification_result
            }
        )
    else:
        logger.error(f"创建审批请求失败: userid={userid}")
        return error_response('提交审批请求失败，请稍后重试')


@web_bp.route('/update_user', methods=['POST'])
@handle_exceptions
def update_user_form():
    """处理Web表单提交的用户更新请求"""
    # 获取表单数据
    userid = request.form.get('userid', '').strip()
    location = request.form.get('location', '').strip()
    is_leader_value = request.form.get('is_leader')  # 复选框：'on' 或 None

    # 处理is_leader参数（可选）
    # 如果复选框未选中，is_leader_value为None，我们传None给API（不更新负责人状态）
    # 如果复选框选中，is_leader_value为'on'，我们传1给API（设为负责人）
    is_leader = 1 if is_leader_value == 'on' else (0 if is_leader_value == 'off' else None)

    # 验证必填字段
    if not userid or not location:
        return error_response('员工号和Location都是必填的')

    # 根据location获取新的department id
    department_id = DepartmentService.get_department_id(location)
    if department_id is None:
        return error_response(f'未找到匹配的部门ID，location: {location}')

    # 直接调用企业微信API更新用户部门
    result = UserService.update_user(userid, department_id, is_leader)

    # 记录到数据库
    status = 'success' if result.get('errcode') == 0 else 'failed'
    error_msg = None if status == 'success' else result.get('errmsg', '未知错误')
    Database.add_record(
        userid=userid,
        name='',
        email='',
        mobile='',
        location=location,
        department_id=department_id,
        operation_type='update',
        status=status,
        error_message=error_msg,
        ip_address=request.remote_addr
    )

    if result.get('errcode') == 0:
        return success_response(
            message=f'用户部门更新成功！员工号: {userid}, 新部门ID: {department_id}' +
                    (f', 负责人状态: {"是" if is_leader == 1 else "否"}' if is_leader is not None else ''),
            data={
                'userid': userid,
                'new_department_id': department_id,
                'location': location,
                'is_leader': is_leader
            }
        )
    else:
        # 根据错误码返回友好的错误信息
        errcode = result.get('errcode')
        errmsg = result.get('errmsg', '未知错误')

        error_messages = {
            60111: f'用户不存在: {userid}',
            60112: f'userid 错误: {userid}',
            60123: f'无效的部门ID: {department_id}',
            60124: f'无效的部门ID: {department_id}',
        }

        message = error_messages.get(errcode, f'更新失败: {errmsg} (错误码: {errcode})')

        return error_response(message=message, errcode=errcode)
