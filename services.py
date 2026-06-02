"""
业务逻辑服务模块
处理企业微信用户创建、部门查询等业务逻辑
"""
import re
import pandas as pd
import requests
import logging
from typing import Optional

from config import wecom, wecom_contact, wecom_app, Config

logger = logging.getLogger(__name__)


class DepartmentService:
    """部门服务类：从门店 Excel 用 Location 解析企业微信 department id"""

    _LOCATION_FALLBACKS = ('Location', 'location', '门店', '门店位置')
    _STORE_NAME_FALLBACKS = ('Store_Name', 'store_name', 'Store Name', 'store name')
    _DEPT_ID_FALLBACKS = (
        'Department_ID',
        'Department Id',
        'DepartmentID',
        'department_id',
        'Address id',
        'Address Id',
        'address_id',
    )

    @staticmethod
    def _read_store_excel():
        """读取门店表为 DataFrame（列名 strip，可选指定 sheet）。"""
        kwargs = {}
        name = getattr(Config, 'EXCEL_SHEET_NAME', '') or ''
        if name:
            if name.isdigit():
                kwargs['sheet_name'] = int(name)
            else:
                kwargs['sheet_name'] = name
        kwargs.setdefault('engine', 'openpyxl')
        df = pd.read_excel(Config.EXCEL_FILE, **kwargs)
        df.columns = [str(c).strip() for c in df.columns]
        return df

    @staticmethod
    def _resolve_column(df, primary: str, fallbacks: tuple) -> Optional[str]:
        """在表头中解析列名：优先环境变量指定列，否则 primary，再尝试 fallbacks（大小写不敏感）。"""
        cols = list(df.columns)
        if primary and primary in cols:
            return primary
        lower_map = {str(c).strip().lower(): c for c in cols}
        if primary and primary.lower() in lower_map:
            return lower_map[primary.lower()]
        for c in fallbacks:
            if c in cols:
                return c
            cl = c.lower()
            if cl in lower_map:
                return lower_map[cl]
        return None

    @staticmethod
    def _location_column(df):
        custom = getattr(Config, 'EXCEL_LOCATION_COLUMN', None) or 'Location'
        return DepartmentService._resolve_column(
            df, custom, DepartmentService._LOCATION_FALLBACKS
        )

    @staticmethod
    def _department_id_column(df):
        custom = (getattr(Config, 'EXCEL_DEPARTMENT_ID_COLUMN', None) or '').strip()
        if custom:
            return DepartmentService._resolve_column(df, custom, ())
        return DepartmentService._resolve_column(df, '', DepartmentService._DEPT_ID_FALLBACKS)

    @staticmethod
    def _store_name_column(df) -> Optional[str]:
        return DepartmentService._resolve_column(df, '', DepartmentService._STORE_NAME_FALLBACKS)

    @staticmethod
    def _rows_for_location(df, loc_col: str, location: str) -> pd.DataFrame:
        """按 Location 匹配：先精确（去空格），再大小写不敏感精确，再子串包含（仅当唯一或部门 ID 一致时采用）。"""
        needle = (location or '').strip()
        if not needle:
            return df.iloc[0:0]

        series = df[loc_col].astype(str).str.strip()
        exact = df[series == needle]
        if not exact.empty:
            return exact

        lower_needle = needle.casefold()
        ci = df[series.str.casefold() == lower_needle]
        if not ci.empty:
            return ci

        contains = df[series.str.contains(re.escape(needle), case=False, na=False, regex=True)]
        if contains.empty:
            return contains

        dept_col = DepartmentService._department_id_column(df)
        if not dept_col:
            return contains.iloc[0:0]

        ids = contains[dept_col].dropna().unique()
        if len(ids) == 1:
            return contains
        logger.warning(
            f"Location 子串匹配到多行且部门 ID 不一致: query={needle!r}, 命中行数={len(contains)}, ids={ids.tolist()}"
        )
        return df.iloc[0:0]

    @staticmethod
    def get_department_id(location):
        """
        根据 location 从 Excel 门店表解析企业微信部门 ID（写入 user/create 的 department 字段）。

        列名：
          - Location：可用环境变量 EXCEL_LOCATION_COLUMN 指定，默认识别 Location / 门店 等。
          - 部门 ID：可用 EXCEL_DEPARTMENT_ID_COLUMN 指定；未指定时自动识别
            Department_ID、Address id 等列。

        匹配顺序：精确 → 忽略大小写精确 → 子串（仅当唯一命中或命中行部门 ID 相同）。
        """
        try:
            df = DepartmentService._read_store_excel()
            loc_col = DepartmentService._location_column(df)
            dept_col = DepartmentService._department_id_column(df)

            if not loc_col:
                logger.error('门店 Excel 中未找到 Location 列，请检查表头或设置 EXCEL_LOCATION_COLUMN')
                return None
            if not dept_col:
                logger.error(
                    '门店 Excel 中未找到部门 ID 列，请增加 Department_ID（或 Address id）列，'
                    '或设置 EXCEL_DEPARTMENT_ID_COLUMN'
                )
                return None

            result = DepartmentService._rows_for_location(df, loc_col, location)
            if result.empty:
                store_col = DepartmentService._store_name_column(df)
                if store_col and store_col != loc_col:
                    result = DepartmentService._rows_for_location(df, store_col, location)
            if result.empty:
                logger.warning(f"未找到匹配的部门: query={location!r}")
                return None

            raw_id = result.iloc[0][dept_col]
            department_id = int(float(raw_id)) if pd.notna(raw_id) else None
            if department_id is None:
                logger.warning(f"部门 ID 为空或非数字: Location={location!r}, cell={raw_id!r}")
                return None

            logger.info(f"找到匹配部门: Location={location!r}, column={dept_col}, DepartmentID={department_id}")
            return department_id

        except Exception as e:
            logger.error(f"读取Excel文件错误: {e}")
            raise

    @staticmethod
    def get_all_locations():
        """
        获取门店下拉/搜索用的列表：仅使用门店位置列（表头 Location / location 等，由
        EXCEL_LOCATION_COLUMN 与 _LOCATION_FALLBACKS 解析），不合并其他列。
        """
        try:
            df = DepartmentService._read_store_excel()
            loc_col = DepartmentService._location_column(df)
            if not loc_col:
                logger.error('门店 Excel 中未找到门店位置列，请检查表头或设置 EXCEL_LOCATION_COLUMN')
                return []

            s = df[loc_col].dropna().astype(str).str.strip()
            s = s[(s != '') & (s.str.lower() != 'nan')]
            # 保持 Excel 中首次出现的顺序
            return s.drop_duplicates().tolist()
        except Exception as e:
            logger.exception(
                '读取门店 Excel 失败（下拉列表为空）。若 Excel 正被本机打开，请先关闭文件再重试。'
                f' 文件: {Config.EXCEL_FILE} 原因: {e}'
            )
            return []


class UserService:
    """用户服务类"""

    @staticmethod
    def create_user(name, userid, email, department_id, mobile, is_leader=0):
        """
        调用企业微信API创建用户

        Args:
            name: 用户姓名
            userid: 用户ID（员工号）
            email: 邮箱
            department_id: 部门ID
            mobile: 手机号（必填）
            is_leader: 是否为部门负责人 (0=否, 1=是)，可选

        Returns:
            dict: API响应结果
        """
        try:
            # 获取最新的access token
            access_token = wecom.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/user/create?access_token={access_token}'

            # 构建用户数据
            data = {
                "userid": userid,
                "name": name,
                "department": [department_id],
                "email": email,
                "mobile": mobile,
                "enable": 1
            }

            # 添加是否为部门负责人（可选参数）
            if is_leader:
                data["is_leader_in_dept"] = [1]  # 在部门中为负责人
            else:
                data["is_leader_in_dept"] = [0]  # 在部门中为普通成员

            logger.info(f"正在创建用户: userid={userid}, name={name}, department={department_id}, is_leader={is_leader}")

            response = requests.post(url, json=data, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                logger.info(f"用户创建成功: userid={userid}")
            else:
                logger.error(f"用户创建失败: userid={userid}, error={result.get('errmsg')}")

            return result

        except requests.RequestException as e:
            error_msg = f"请求企业微信API错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}
        except Exception as e:
            error_msg = f"创建用户时发生错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}

    @staticmethod
    def get_user(userid):
        """
        调用企业微信API获取用户信息

        警告：此方法使用企业微信的 user/get API，该接口可能受到IP白名单限制。
        如果遇到权限问题，请在企业微信后台配置可信IP，或避免使用此接口。

        Args:
            userid: 用户ID（员工号）

        Returns:
            dict: API响应结果
        """
        try:
            # 获取最新的access token
            access_token = wecom.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/user/get?access_token={access_token}&userid={userid}'

            logger.info(f"正在获取用户信息: userid={userid}")

            response = requests.get(url, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                logger.info(f"用户信息获取成功: userid={userid}")
            else:
                logger.error(f"用户信息获取失败: userid={userid}, error={result.get('errmsg')}")

            return result

        except requests.RequestException as e:
            error_msg = f"请求企业微信API错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}
        except Exception as e:
            error_msg = f"获取用户信息时发生错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}

    @staticmethod
    def update_user(userid, department_id, is_leader=None):
        """
        调用企业微信API更新用户部门

        Args:
            userid: 用户ID（员工号）
            department_id: 新的部门ID
            is_leader: 是否为部门负责人 (0=否, 1=是, None=不更新)，可选

        Returns:
            dict: API响应结果
        """
        try:
            # 获取最新的access token
            access_token = wecom.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/user/update?access_token={access_token}'

            # 构建更新数据
            data = {
                "userid": userid,
                "department": [department_id]
            }

            # 添加是否为部门负责人（可选参数）
            if is_leader is not None:
                data["is_leader_in_dept"] = [1] if is_leader else [0]

            logger.info(f"正在更新用户部门: userid={userid}, new_department={department_id}, is_leader={is_leader}")

            response = requests.post(url, json=data, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                logger.info(f"用户部门更新成功: userid={userid}, department={department_id}")
            else:
                logger.error(f"用户部门更新失败: userid={userid}, error={result.get('errmsg')}")

            return result

        except requests.RequestException as e:
            error_msg = f"请求企业微信API错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}
        except Exception as e:
            error_msg = f"更新用户部门时发生错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}

    @staticmethod
    def validate_user_data(name, userid, email, location, mobile=None):
        """
        验证用户数据

        Args:
            name: 姓名
            userid: 员工号
            email: 邮箱
            location: 位置
            mobile: 手机号（必填）

        Returns:
            tuple: (is_valid, error_message)
        """
        # 验证必填字段
        if not all([name, userid, email, location, mobile]):
            return False, "所有字段都是必填的（包括手机号）"

        # 验证手机号格式（11位数字）
        if not mobile.isdigit():
            return False, "手机号只能包含数字"

        if len(mobile) != 11:
            return False, "手机号必须是11位数字"

        # 验证员工号格式（只允许字母、数字、下划线，长度1-64）
        if not userid.replace('_', '').replace('-', '').isalnum():
            return False, "员工号只能包含字母、数字、下划线和连字符"

        if len(userid) < 1 or len(userid) > 64:
            return False, "员工号长度必须在1-64个字符之间"

        # 验证邮箱格式（简单验证）
        if '@' not in email or '.' not in email.split('@')[-1]:
            return False, "邮箱格式不正确"

        # 验证姓名长度（1-64个字符）
        if len(name) < 1 or len(name) > 64:
            return False, "姓名长度必须在1-64个字符之间"

        return True, None


class ExternalContactService:
    """企业微信客户联系服务类"""

    @staticmethod
    def get_unassigned_list(page_size=100, cursor=''):
        """
        获取待分配的离职成员列表

        Args:
            page_size: 每页大小，最大1000
            cursor: 分页游标，首次调用传空字符串

        Returns:
            dict: API响应结果
        """
        try:
            if not wecom_contact:
                return {
                    'errcode': -1,
                    'errmsg': '客户联系应用未配置'
                }

            # 获取access token
            access_token = wecom_contact.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/externalcontact/get_unassigned_list?access_token={access_token}'

            # 正确的API参数：只需要 cursor 和 page_size
            data = {
                'cursor': cursor,
                'page_size': page_size
            }

            logger.info(f"正在获取待分配的离职成员列表: cursor={cursor}, page_size={page_size}")

            response = requests.post(url, json=data, timeout=30)
            result = response.json()

            if result.get('errcode') == 0:
                info_list = result.get('info', [])
                logger.info(f"成功获取待分配的离职成员列表: 共 {len(info_list)} 条记录, next_cursor={result.get('next_cursor')}, is_last={result.get('is_last')}")
                return result
            else:
                logger.error(f"获取待分配的离职成员列表失败: {result.get('errmsg')}")
                return result

        except requests.RequestException as e:
            error_msg = f"请求企业微信API错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}
        except Exception as e:
            error_msg = f"获取待分配的离职成员列表时发生错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}

    @staticmethod
    def get_all_unassigned_list(max_employees=3000):
        """
        获取待分配的离职成员列表（自动分页，最多获取3000个离职员工的信息）

        Args:
            max_employees: 最大获取离职员工数量，默认3000个员工
                         注意：这是离职员工数量限制，不是记录数限制
                         每个员工可能有多个客户，所以实际记录数可能超过3000

        Returns:
            dict: 包含离职成员信息的结果
        """
        try:
            all_info = []
            unique_employees = set()  # 用于统计唯一的离职员工数量
            page_size = 1000  # 使用最大值1000
            cursor = ''  # 首次调用传空字符串
            has_more = True

            while has_more:
                result = ExternalContactService.get_unassigned_list(
                    page_size=page_size,
                    cursor=cursor
                )

                if result.get('errcode') != 0:
                    return result

                info_list = result.get('info', [])
                all_info.extend(info_list)

                # 统计当前已获取的唯一离职员工数量
                for item in info_list:
                    handover_userid = item.get('handover_userid', '')
                    if handover_userid:
                        unique_employees.add(handover_userid)

                current_employee_count = len(unique_employees)

                # 检查是否已达到最大离职员工数量限制
                if current_employee_count >= max_employees:
                    logger.info(f"已达到最大离职员工数量限制: {max_employees} 人，停止获取")
                    logger.info(f"当前已获取 {len(all_info)} 条记录（包含 {current_employee_count} 个离职员工）")
                    break

                # 检查是否还有更多数据
                is_last = result.get('is_last', True)
                cursor = result.get('next_cursor', '')  # 获取下一页的游标

                logger.info(f"已获取 {len(all_info)} 条记录（{current_employee_count} 个离职员工）, is_last={is_last}")

                if is_last:
                    has_more = False

            final_employee_count = len(unique_employees)
            logger.info(f"获取待分配的离职成员列表完成: 共 {len(all_info)} 条记录，包含 {final_employee_count} 个离职员工")

            return {
                'errcode': 0,
                'errmsg': 'ok',
                'info': all_info,
                'total': len(all_info),
                'total_employees': final_employee_count,  # 离职员工总数
                'is_limited': final_employee_count >= max_employees  # 标记是否达到员工数量限制
            }

        except Exception as e:
            error_msg = f"获取待分配的离职成员列表时发生错误: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                'errcode': -1,
                'errmsg': error_msg
            }

    @staticmethod
    def clean_unassigned_data(raw_info):
        """
        清洗待分配的离职成员数据

        Args:
            raw_info: 原始数据列表

        Returns:
            dict: 清洗后的数据，包含统计信息和详细列表
        """
        from datetime import datetime
        from collections import defaultdict

        if not raw_info:
            return {
                'total_customers': 0,
                'total_employees': 0,
                'employees': [],
                'raw_count': 0
            }

        # 按离职员工分组统计
        employee_stats = defaultdict(lambda: {
            'handover_userid': '',
            'customers': [],
            'customer_count': 0,
            'dimission_time': None,
            'dimission_time_formatted': ''
        })

        # 数据去重和清洗
        seen_pairs = set()  # 用于去重 (handover_userid, external_userid)

        for item in raw_info:
            handover_userid = item.get('handover_userid', '').strip()
            external_userid = item.get('external_userid', '').strip()
            dimission_time = item.get('dimission_time', 0)

            # 过滤无效数据
            if not handover_userid or not external_userid:
                logger.warning(f"发现无效数据: {item}")
                continue

            # 去重
            pair_key = (handover_userid, external_userid)
            if pair_key in seen_pairs:
                logger.debug(f"发现重复数据: {pair_key}")
                continue
            seen_pairs.add(pair_key)

            # 格式化离职时间
            dimission_time_formatted = ''
            if dimission_time:
                try:
                    dt = datetime.fromtimestamp(dimission_time)
                    dimission_time_formatted = dt.strftime('%Y-%m-%d %H:%M:%S')
                except Exception as e:
                    logger.warning(f"时间戳转换失败: {dimission_time}, 错误: {e}")
                    dimission_time_formatted = str(dimission_time)

            # 汇总到员工统计
            if handover_userid not in employee_stats:
                employee_stats[handover_userid]['handover_userid'] = handover_userid
                employee_stats[handover_userid]['dimission_time'] = dimission_time
                employee_stats[handover_userid]['dimission_time_formatted'] = dimission_time_formatted

            employee_stats[handover_userid]['customers'].append(external_userid)
            employee_stats[handover_userid]['customer_count'] += 1

        # 转换为列表并排序（按客户数量降序）
        employees_list = list(employee_stats.values())
        employees_list.sort(key=lambda x: x['customer_count'], reverse=True)

        # 计算总计
        total_customers = sum(emp['customer_count'] for emp in employees_list)
        total_employees = len(employees_list)

        logger.info(f"数据清洗完成: 原始记录={len(raw_info)}, 有效记录={len(seen_pairs)}, "
                   f"离职员工数={total_employees}, 待分配客户数={total_customers}")

        return {
            'total_customers': total_customers,
            'total_employees': total_employees,
            'employees': employees_list,
            'raw_count': len(raw_info),
            'valid_count': len(seen_pairs)
        }


class NotificationService:
    """通知服务类"""

    @staticmethod
    def get_department_leaders(department_id):
        """
        获取指定部门的负责人列表

        Args:
            department_id: 部门ID

        Returns:
            list: 负责人userid列表
        """
        try:
            if not wecom_app or not wecom_app.agent_id or not wecom_app.app_secret:
                logger.warning("未配置应用消息，无法查询部门负责人")
                return []

            # 使用自建应用的access token（有通讯录读取权限）
            access_token = wecom_app.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/user/list?access_token={access_token}&department_id={department_id}&fetch_child=0'

            logger.info(f"正在获取部门负责人: department_id={department_id}")

            response = requests.get(url, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                userlist = result.get('userlist', [])
                # 筛选出is_leader_in_dept为1的用户
                leaders = []
                for user in userlist:
                    is_leader_list = user.get('is_leader_in_dept', [])
                    # 检查当前部门的负责人状态
                    # is_leader_in_dept是一个数组，对应department数组的每个部门
                    department_list = user.get('department', [])
                    if department_id in department_list:
                        # 找到对应部门的索引
                        try:
                            dept_index = department_list.index(department_id)
                            if dept_index < len(is_leader_list) and is_leader_list[dept_index] == 1:
                                leaders.append(user.get('userid'))
                        except (ValueError, IndexError):
                            continue

                logger.info(f"部门 {department_id} 的负责人: {leaders}")
                return leaders
            else:
                logger.error(f"获取部门成员列表失败: {result.get('errmsg')}")
                return []

        except requests.RequestException as e:
            logger.error(f"请求企业微信API错误: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"获取部门负责人时发生错误: {str(e)}")
            return []

    @staticmethod
    def send_approval_notification(userids, applicant_name, applicant_userid, location, request_id):
        """
        发送审批通知给指定用户

        Args:
            userids: 接收通知的用户ID列表
            applicant_name: 申请人姓名
            applicant_userid: 申请人员工号
            location: 门店位置
            request_id: 审批请求ID

        Returns:
            dict: API响应结果
        """
        try:
            if not wecom_app or not wecom_app.agent_id or not wecom_app.app_secret:
                logger.warning("未配置应用消息，跳过发送通知")
                return {
                    'errcode': -1,
                    'errmsg': '未配置应用消息'
                }

            if not userids:
                logger.warning("接收通知的用户列表为空，跳过发送")
                return {
                    'errcode': -1,
                    'errmsg': '接收用户列表为空'
                }

            # 获取access token
            access_token = wecom_app.get_access_token()

            url = f'https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={access_token}'

            # 构建审批链接
            approval_url = f"{Config.APPROVAL_URL}?request_id={request_id}"

            # 构建文本卡片消息
            message_content = f"""📋 新的账号创建申请

申请人：{applicant_name}
员工号：{applicant_userid}
门店位置：{location}

请点击下方链接进行审批"""

            data = {
                "touser": "|".join(userids),  # 用户ID列表，用|分隔
                "msgtype": "textcard",
                "agentid": int(wecom_app.agent_id),
                "textcard": {
                    "title": "【待审批】账号创建申请",
                    "description": message_content,
                    "url": approval_url,
                    "btntxt": "立即审批"
                }
            }

            logger.info(f"正在发送审批通知: userids={userids}, applicant={applicant_name}({applicant_userid}), location={location}")

            response = requests.post(url, json=data, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                logger.info(f"✅ 审批通知发送成功: 已通知 {len(userids)} 人")
            else:
                logger.error(f"❌ 审批通知发送失败: {result.get('errmsg')}")

            return result

        except requests.RequestException as e:
            error_msg = f"请求企业微信API错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}
        except Exception as e:
            error_msg = f"发送审批通知时发生错误: {str(e)}"
            logger.error(error_msg)
            return {"errcode": -1, "errmsg": error_msg}

    @staticmethod
    def notify_department_leaders(department_id, applicant_name, applicant_userid, location, request_id):
        """
        通知部门负责人有新的账号创建申请

        Args:
            department_id: 部门ID
            applicant_name: 申请人姓名
            applicant_userid: 申请人员工号
            location: 门店位置
            request_id: 审批请求ID

        Returns:
            dict: 通知结果
        """
        try:
            # 获取部门负责人列表
            leaders = NotificationService.get_department_leaders(department_id)

            if not leaders:
                logger.warning(f"部门 {department_id} ({location}) 没有负责人，无法发送通知")
                return {
                    'success': False,
                    'message': '该门店没有负责人',
                    'leaders': []
                }

            # 发送通知
            result = NotificationService.send_approval_notification(
                userids=leaders,
                applicant_name=applicant_name,
                applicant_userid=applicant_userid,
                location=location,
                request_id=request_id
            )

            if result.get('errcode') == 0:
                return {
                    'success': True,
                    'message': f'已通知 {len(leaders)} 位负责人',
                    'leaders': leaders
                }
            else:
                return {
                    'success': False,
                    'message': f'通知发送失败: {result.get("errmsg")}',
                    'leaders': leaders
                }

        except Exception as e:
            logger.error(f"通知部门负责人时发生错误: {str(e)}")
            return {
                'success': False,
                'message': f'通知失败: {str(e)}',
                'leaders': []
            }
