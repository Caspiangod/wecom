"""
管理后台路由蓝图
"""
import logging
import pandas as pd
from flask import Blueprint, request, session
from config import Config
from database import Database
from services import DepartmentService, UserService, ExternalContactService
from utils import (
    success_response,
    error_response,
    paginated_response,
    require_login,
    handle_exceptions,
    log_operation,
    create_excel_response,
    create_template_excel,
    validate_excel_columns,
    rename_columns,
    map_chinese_values
)

logger = logging.getLogger(__name__)

admin_bp = Blueprint('admin', __name__, url_prefix='/api')


# ========== 登录认证 ==========

@admin_bp.route('/login', methods=['POST'])
@handle_exceptions
def login():
    """管理后台登录接口"""
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()

    if not username or not password:
        return error_response('用户名和密码不能为空', status_code=400)

    # 验证账号密码
    if username == Config.ADMIN_USERNAME and password == Config.ADMIN_PASSWORD:
        # 登录成功，设置session
        session['logged_in'] = True
        session['username'] = username
        logger.info(f"管理员登录成功: {username}, IP: {request.remote_addr}")
        return success_response('登录成功')
    else:
        logger.warning(f"登录失败: {username}, IP: {request.remote_addr}")
        return error_response('用户名或密码错误', status_code=401)


@admin_bp.route('/logout', methods=['POST'])
@handle_exceptions
def logout():
    """管理后台登出接口"""
    username = session.get('username', 'unknown')
    session.clear()
    logger.info(f"管理员登出: {username}, IP: {request.remote_addr}")
    return success_response('登出成功')


@admin_bp.route('/check_auth', methods=['GET'])
@handle_exceptions
def check_auth():
    """检查登录状态接口"""
    logged_in = session.get('logged_in', False)
    username = session.get('username', '')
    return success_response(
        data={
            'logged_in': logged_in,
            'username': username
        }
    )


# ========== 用户操作记录 ==========

@admin_bp.route('/records', methods=['GET'])
@require_login
@handle_exceptions
def get_records():
    """获取用户操作记录列表"""
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('page_size', 20))
    search = request.args.get('search', '').strip()
    operation_type = request.args.get('operation_type', '').strip()

    offset = (page - 1) * page_size
    records = Database.get_all_records(
        limit=page_size,
        offset=offset,
        search=search if search else None,
        operation_type=operation_type if operation_type else None
    )

    total = Database.get_total_count(
        search=search if search else None,
        operation_type=operation_type if operation_type else None
    )

    return paginated_response(records, total, page, page_size)


@admin_bp.route('/statistics', methods=['GET'])
@require_login
@handle_exceptions
def get_statistics():
    """获取统计数据"""
    stats = Database.get_statistics()
    return success_response(data=stats)


@admin_bp.route('/export_records', methods=['GET'])
@require_login
@handle_exceptions
def export_records():
    """导出用户操作记录到Excel"""
    # 获取筛选参数
    search = request.args.get('search', '').strip()
    operation_type = request.args.get('operation_type', '').strip()

    # 获取所有符合条件的记录（不分页）
    records = Database.get_all_records(
        limit=10000,
        offset=0,
        search=search if search else None,
        operation_type=operation_type if operation_type else None
    )

    if not records:
        return error_response('没有可导出的数据', status_code=404)

    # 转换为DataFrame并处理
    df = pd.DataFrame(records)

    # 列名映射
    column_names = {
        'id': 'ID',
        'userid': '员工号',
        'name': '姓名',
        'email': '邮箱',
        'mobile': '手机号',
        'location': '门店位置',
        'department_id': '部门ID',
        'operation_type': '操作类型',
        'status': '状态',
        'error_message': '错误信息',
        'created_at': '操作时间',
        'ip_address': 'IP地址'
    }

    df = rename_columns(df, column_names)

    # 格式化为中文
    df = map_chinese_values(df, {
        '操作类型': {'create': '创建', 'update': '更新'},
        '状态': {'success': '成功', 'failed': '失败'}
    })

    logger.info(f"导出记录成功: {len(records)}条, 筛选条件: search={search}, operation_type={operation_type}")

    return create_excel_response(df, sheet_name='操作记录', filename='操作记录')


# ========== 批量导入 ==========

@admin_bp.route('/batch_import', methods=['POST'])
@require_login
@log_operation('批量导入')
@handle_exceptions
def batch_import():
    """批量导入用户"""
    if 'file' not in request.files:
        return error_response('未找到上传的文件', status_code=400)

    file = request.files['file']
    if file.filename == '':
        return error_response('文件名为空', status_code=400)

    if not file.filename.endswith(('.xlsx', '.xls')):
        return error_response('仅支持 Excel 文件（.xlsx, .xls）', status_code=400)

    # 读取 Excel 文件
    df = pd.read_excel(file)

    # 验证必填列
    required_columns = ['姓名', '员工号', '邮箱', '手机号', '门店位置']
    is_valid, missing_columns = validate_excel_columns(df, required_columns)
    if not is_valid:
        return error_response(f'缺少必填列: {", ".join(missing_columns)}', status_code=400)

    # 批量创建用户
    results = []
    success_count = 0
    failed_count = 0

    for index, row in df.iterrows():
        try:
            name = str(row['姓名']).strip()
            userid = str(row['员工号']).strip()
            email = str(row['邮箱']).strip()
            mobile = str(row['手机号']).strip()
            location = str(row['门店位置']).strip()

            # 验证数据
            is_valid, error_msg = UserService.validate_user_data(name, userid, email, location, mobile)
            if not is_valid:
                results.append({
                    'row': index + 2,
                    'userid': userid,
                    'name': name,
                    'status': 'failed',
                    'message': error_msg
                })
                failed_count += 1
                continue

            # 获取部门ID
            department_id = DepartmentService.get_department_id(location)
            if department_id is None:
                results.append({
                    'row': index + 2,
                    'userid': userid,
                    'name': name,
                    'status': 'failed',
                    'message': f'未找到匹配的部门: {location}'
                })
                failed_count += 1
                continue

            # 调用API创建用户
            result = UserService.create_user(name, userid, email, department_id, mobile)

            # 记录结果
            status = 'success' if result.get('errcode') == 0 else 'failed'
            error_message = None if status == 'success' else result.get('errmsg', '未知错误')

            # 保存到数据库
            Database.add_record(
                userid=userid,
                name=name,
                email=email,
                mobile=mobile,
                location=location,
                department_id=department_id,
                operation_type='create',
                status=status,
                error_message=error_message,
                ip_address=request.remote_addr
            )

            results.append({
                'row': index + 2,
                'userid': userid,
                'name': name,
                'status': status,
                'message': '创建成功' if status == 'success' else error_message
            })

            if status == 'success':
                success_count += 1
            else:
                failed_count += 1

        except Exception as e:
            results.append({
                'row': index + 2,
                'userid': userid if 'userid' in locals() else '未知',
                'name': name if 'name' in locals() else '未知',
                'status': 'failed',
                'message': f'处理错误: {str(e)}'
            })
            failed_count += 1

    logger.info(f"批量导入完成: 成功={success_count}, 失败={failed_count}")

    return success_response(
        message=f'批量导入完成：成功 {success_count} 条，失败 {failed_count} 条',
        data={
            'total': len(df),
            'success_count': success_count,
            'failed_count': failed_count,
            'results': results
        }
    )


@admin_bp.route('/export_template', methods=['GET'])
@handle_exceptions
def export_template():
    """导出 Excel 导入模板"""
    template_data = {
        '姓名': ['张三', '李四'],
        '员工号': ['emp001', 'emp002'],
        '邮箱': ['zhang@example.com', 'li@example.com'],
        '手机号': ['13800138000', '13900139000'],
        '门店位置': ['Greater CN-CN-Beijing Qinghe MIXC Retail Lite L126', 'APAC-CN-Beijing-Huamao']
    }

    return create_template_excel(template_data, sheet_name='用户导入模板', filename='用户导入模板')


# ========== 外部联系人 - 待分配离职成员 ==========

@admin_bp.route('/unassigned_list', methods=['GET'])
@require_login
@handle_exceptions
def get_unassigned_list_api():
    """获取待分配的离职成员列表（已清洗的数据）"""
    logger.info(f"开始获取待分配的离职成员列表, 操作者: {session.get('username')}, IP: {request.remote_addr}")

    # 调用服务层获取原始数据
    result = ExternalContactService.get_all_unassigned_list()

    if result.get('errcode') == 0:
        raw_info = result.get('info', [])

        # 使用清洗方法处理数据
        cleaned_data = ExternalContactService.clean_unassigned_data(raw_info)

        logger.info(f"✅ 数据清洗完成 - 原始: {cleaned_data['raw_count']}条, "
                   f"有效: {cleaned_data['valid_count']}条, "
                   f"离职员工: {cleaned_data['total_employees']}人, "
                   f"待分配客户: {cleaned_data['total_customers']}个")

        return success_response(
            message='获取成功',
            data={
                'total_customers': cleaned_data['total_customers'],
                'total_employees': cleaned_data['total_employees'],
                'employees': cleaned_data['employees'],
                'statistics': {
                    'raw_count': cleaned_data['raw_count'],
                    'valid_count': cleaned_data['valid_count'],
                    'duplicate_removed': cleaned_data['raw_count'] - cleaned_data['valid_count']
                }
            }
        )
    else:
        error_msg = result.get('errmsg', '未知错误')
        logger.error(f"获取待分配的离职成员列表失败: {error_msg}")
        return error_response(f'获取失败: {error_msg}', errcode=result.get('errcode'), status_code=400)


@admin_bp.route('/unassigned_statistics', methods=['GET'])
@require_login
@handle_exceptions
def get_unassigned_statistics_api():
    """获取待分配离职成员统计数据（已清洗的数据）"""
    # 获取原始数据
    result = ExternalContactService.get_all_unassigned_list()

    if result.get('errcode') != 0:
        return error_response(result.get('errmsg', '获取数据失败'), status_code=400)

    raw_info = result.get('info', [])

    # 使用清洗方法处理数据
    cleaned_data = ExternalContactService.clean_unassigned_data(raw_info)

    # 准备返回前10个离职员工的数据
    top_employees = []
    for emp in cleaned_data['employees'][:10]:
        top_employees.append({
            'userid': emp['handover_userid'],
            'customer_count': emp['customer_count'],
            'dimission_time': emp['dimission_time'],
            'dimission_time_formatted': emp['dimission_time_formatted']
        })

    logger.info(f"✅ 待分配离职成员统计完成 - 有效客户: {cleaned_data['total_customers']}个, "
               f"离职员工: {cleaned_data['total_employees']}人")

    return success_response(
        data={
            'total_customers': cleaned_data['total_customers'],
            'total_handover_users': cleaned_data['total_employees'],
            'handover_list': top_employees,
            'data_quality': {
                'raw_count': cleaned_data['raw_count'],
                'valid_count': cleaned_data['valid_count'],
                'duplicate_removed': cleaned_data['raw_count'] - cleaned_data['valid_count']
            }
        }
    )


# ========== 审批管理 ==========

@admin_bp.route('/approval_requests', methods=['GET'])
@require_login
@handle_exceptions
def get_approval_requests():
    """获取审批请求列表"""
    # 获取查询参数
    status = request.args.get('status', 'pending')  # pending/approved/rejected/all
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 50))
    offset = (page - 1) * per_page

    # 获取审批请求
    if status == 'all':
        requests_list = Database.get_approval_requests(status=None, limit=per_page, offset=offset)
    else:
        requests_list = Database.get_approval_requests(status=status, limit=per_page, offset=offset)

    # 获取统计数据
    stats = Database.get_approval_statistics()

    logger.info(f"管理员查询审批请求: status={status}, page={page}, 共{len(requests_list)}条")

    return success_response(
        data={
            'requests': requests_list,
            'statistics': stats,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': stats.get('pending_count', 0) if status == 'pending' else stats.get('total_count', 0)
            }
        }
    )


@admin_bp.route('/approval_requests/<int:request_id>/approve', methods=['POST'])
@require_login
@handle_exceptions
@log_operation('批准账号申请')
def approve_request(request_id):
    """批准审批请求"""
    import json

    # 获取审批备注
    data = request.get_json() or {}
    note = data.get('note', '').strip()

    # 获取审批请求详情
    approval_request = Database.get_approval_request(request_id)
    if not approval_request:
        return error_response('审批请求不存在', status_code=404)

    # 检查状态
    if approval_request['approval_status'] != 'pending':
        return error_response(f'该请求已经被处理，当前状态: {approval_request["approval_status"]}', status_code=400)

    # 调用企业微信API创建账号
    result = UserService.create_user(
        name=approval_request['name'],
        userid=approval_request['userid'],
        email=approval_request['email'],
        department_id=approval_request['department_id'],
        mobile=approval_request['mobile'],
        is_leader=approval_request.get('is_leader', 0)  # 获取是否为负责人
    )

    # 获取管理员信息
    admin_user = session.get('username', 'admin')

    if result.get('errcode') == 0:
        # 创建成功，更新审批请求状态
        Database.update_approval_request(
            request_id=request_id,
            approval_status='approved',
            approved_by=admin_user,
            approval_note=note,
            wecom_result=json.dumps(result, ensure_ascii=False)
        )

        # 同时记录到操作日志
        Database.add_record(
            userid=approval_request['userid'],
            name=approval_request['name'],
            email=approval_request['email'],
            mobile=approval_request['mobile'],
            location=approval_request['location'],
            department_id=approval_request['department_id'],
            operation_type='create',
            status='success',
            error_message=None,
            ip_address=f"APPROVED_BY:{admin_user}"
        )

        logger.info(f"✅ 审批请求已批准: request_id={request_id}, userid={approval_request['userid']}, approved_by={admin_user}")

        return success_response(
            message=f'账号创建成功！用户: {approval_request["name"]} ({approval_request["userid"]})',
            data={
                'request_id': request_id,
                'userid': approval_request['userid'],
                'wecom_result': result
            }
        )
    else:
        # 创建失败，更新审批请求状态为已批准但创建失败
        Database.update_approval_request(
            request_id=request_id,
            approval_status='approved',
            approved_by=admin_user,
            approval_note=f"{note} (企业微信创建失败: {result.get('errmsg', '未知错误')})",
            wecom_result=json.dumps(result, ensure_ascii=False)
        )

        # 记录失败日志
        Database.add_record(
            userid=approval_request['userid'],
            name=approval_request['name'],
            email=approval_request['email'],
            mobile=approval_request['mobile'],
            location=approval_request['location'],
            department_id=approval_request['department_id'],
            operation_type='create',
            status='failed',
            error_message=result.get('errmsg', '未知错误'),
            ip_address=f"APPROVED_BY:{admin_user}"
        )

        logger.error(f"❌ 审批已批准但账号创建失败: request_id={request_id}, error={result.get('errmsg')}")

        return error_response(
            message=f'批准成功，但企业微信账号创建失败: {result.get("errmsg", "未知错误")}',
            errcode=result.get('errcode'),
            status_code=400
        )


@admin_bp.route('/approval_requests/<int:request_id>/reject', methods=['POST'])
@require_login
@handle_exceptions
@log_operation('拒绝账号申请')
def reject_request(request_id):
    """拒绝审批请求"""
    import json

    # 获取拒绝原因
    data = request.get_json() or {}
    note = data.get('note', '').strip()

    if not note:
        return error_response('请填写拒绝原因', status_code=400)

    # 获取审批请求详情
    approval_request = Database.get_approval_request(request_id)
    if not approval_request:
        return error_response('审批请求不存在', status_code=404)

    # 检查状态
    if approval_request['approval_status'] != 'pending':
        return error_response(f'该请求已经被处理，当前状态: {approval_request["approval_status"]}', status_code=400)

    # 获取管理员信息
    admin_user = session.get('username', 'admin')

    # 更新审批请求状态为已拒绝
    success = Database.update_approval_request(
        request_id=request_id,
        approval_status='rejected',
        approved_by=admin_user,
        approval_note=note,
        wecom_result=json.dumps({'action': 'rejected', 'reason': note}, ensure_ascii=False)
    )

    if success:
        logger.info(f"❌ 审批请求已拒绝: request_id={request_id}, userid={approval_request['userid']}, rejected_by={admin_user}, reason={note}")

        return success_response(
            message=f'已拒绝账号申请: {approval_request["name"]} ({approval_request["userid"]})',
            data={
                'request_id': request_id,
                'userid': approval_request['userid'],
                'status': 'rejected'
            }
        )
    else:
        return error_response('更新审批状态失败', status_code=500)


@admin_bp.route('/approval_statistics', methods=['GET'])
@require_login
@handle_exceptions
def get_approval_statistics():
    """获取审批统计数据"""
    stats = Database.get_approval_statistics()

    return success_response(
        data=stats
    )
