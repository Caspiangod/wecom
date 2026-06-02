"""
Excel 导入导出工具
"""
import pandas as pd
from io import BytesIO
from flask import send_file
from datetime import datetime


def create_excel_response(df, sheet_name='Sheet1', filename=None, auto_width=True):
    """
    创建Excel文件响应

    Args:
        df: DataFrame对象
        sheet_name: 工作表名称
        filename: 下载文件名（不含时间戳）
        auto_width: 是否自动调整列宽

    Returns:
        Flask send_file响应
    """
    output = BytesIO()

    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)

        # 自动调整列宽
        if auto_width:
            worksheet = writer.sheets[sheet_name]
            for idx, col in enumerate(df.columns, 1):
                max_length = max(
                    df[col].astype(str).apply(len).max(),
                    len(col)
                ) + 2
                # 限制最大宽度为50
                worksheet.column_dimensions[chr(64 + idx)].width = min(max_length, 50)

    output.seek(0)

    # 生成文件名（包含时间戳）
    if filename:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        download_name = f'{filename}_{timestamp}.xlsx'
    else:
        download_name = f'export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=download_name
    )


def validate_excel_columns(df, required_columns):
    """
    验证Excel文件是否包含必填列

    Args:
        df: DataFrame对象
        required_columns: 必填列名列表

    Returns:
        (is_valid, missing_columns)
    """
    missing_columns = [col for col in required_columns if col not in df.columns]
    return len(missing_columns) == 0, missing_columns


def map_chinese_values(df, column_map):
    """
    将DataFrame中的值映射为中文

    Args:
        df: DataFrame对象
        column_map: 列映射字典，格式：{'列名': {'en_value': '中文值'}}

    Returns:
        处理后的DataFrame
    """
    for column, value_map in column_map.items():
        if column in df.columns:
            df[column] = df[column].map(value_map).fillna(df[column])
    return df


def rename_columns(df, column_names):
    """
    重命名DataFrame列名

    Args:
        df: DataFrame对象
        column_names: 列名映射字典，格式：{'old_name': '新名称'}

    Returns:
        处理后的DataFrame
    """
    # 只选择存在的列
    available_columns = {k: v for k, v in column_names.items() if k in df.columns}
    df = df[list(available_columns.keys())]
    df.rename(columns=available_columns, inplace=True)
    return df


def create_template_excel(template_data, sheet_name='模板', filename='template'):
    """
    创建Excel模板文件

    Args:
        template_data: 模板数据字典
        sheet_name: 工作表名称
        filename: 文件名

    Returns:
        Flask send_file响应
    """
    df = pd.DataFrame(template_data)
    return create_excel_response(df, sheet_name=sheet_name, filename=filename, auto_width=True)
