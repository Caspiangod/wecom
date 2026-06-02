"""
统一的API响应格式工具
"""
from flask import jsonify


def success_response(message='操作成功', data=None, status_code=200):
    """成功响应"""
    response = {
        'success': True,
        'message': message
    }
    if data is not None:
        response['data'] = data
    return jsonify(response), status_code


def error_response(message='操作失败', errcode=None, status_code=400, **kwargs):
    """错误响应"""
    response = {
        'success': False,
        'message': message
    }
    if errcode is not None:
        response['errcode'] = errcode
    response.update(kwargs)
    return jsonify(response), status_code


def wecom_error_response(result, default_message='操作失败'):
    """处理企业微信API错误响应"""
    errcode = result.get('errcode')
    errmsg = result.get('errmsg', '未知错误')

    # 常见错误码映射
    error_map = {
        60111: ('用户不存在', 404),
        60112: ('userid 错误', 400),
        60123: ('无效的部门ID', 400),
        60124: ('无效的部门ID', 400),
    }

    if errcode in error_map:
        message, status = error_map[errcode]
        return error_response(message, errcode=errcode, wecom_response=result), status

    return error_response(
        f'{default_message}: {errmsg}',
        errcode=errcode,
        wecom_response=result
    ), 400


def paginated_response(records, total, page, page_size, message='获取成功'):
    """分页响应"""
    return success_response(
        message=message,
        data={
            'records': records,
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size
        }
    )
