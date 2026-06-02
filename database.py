"""
数据库模块 - 用于存储用户操作记录
"""
import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from config import Config

logger = logging.getLogger(__name__)

# 数据库文件路径
DB_FILE = Path(Config.LOG_FILE).parent / 'users.db'


class Database:
    """数据库操作类"""

    @staticmethod
    def init_db():
        """初始化数据库，创建表"""
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            # 创建用户记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS user_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    userid TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT,
                    mobile TEXT,
                    location TEXT,
                    department_id INTEGER,
                    operation_type TEXT,
                    status TEXT,
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    ip_address TEXT
                )
            ''')

            # 创建审批请求表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS approval_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    userid TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT,
                    mobile TEXT,
                    location TEXT,
                    department_id INTEGER,
                    is_leader INTEGER DEFAULT 0,
                    request_type TEXT DEFAULT 'create',
                    approval_status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    created_by TEXT,
                    approved_at TIMESTAMP,
                    approved_by TEXT,
                    approval_note TEXT,
                    wecom_result TEXT
                )
            ''')

            # 尝试为已存在的表添加 is_leader 字段（兼容旧数据库）
            try:
                cursor.execute('ALTER TABLE approval_requests ADD COLUMN is_leader INTEGER DEFAULT 0')
                logger.info("已添加 is_leader 字段到 approval_requests 表")
            except Exception:
                pass  # 字段已存在，忽略错误

            # 创建索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_userid ON user_records(userid)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON user_records(created_at)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_operation_type ON user_records(operation_type)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_requests(approval_status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_approval_created_at ON approval_requests(created_at)')

            conn.commit()
            conn.close()
            logger.info("数据库初始化成功")
            return True
        except Exception as e:
            logger.error(f"数据库初始化失败: {e}")
            return False

    @staticmethod
    def add_record(userid, name, email, mobile, location, department_id,
                   operation_type, status, error_message=None, ip_address=None):
        """
        添加用户操作记录

        Args:
            userid: 员工号
            name: 姓名
            email: 邮箱
            mobile: 手机号
            location: 门店位置
            department_id: 部门ID
            operation_type: 操作类型 (create/update)
            status: 状态 (success/failed)
            error_message: 错误信息
            ip_address: IP地址
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            cursor.execute('''
                INSERT INTO user_records
                (userid, name, email, mobile, location, department_id,
                 operation_type, status, error_message, ip_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (userid, name, email, mobile, location, department_id,
                  operation_type, status, error_message, ip_address))

            conn.commit()
            conn.close()
            return True
        except Exception as e:
            logger.error(f"添加记录失败: {e}")
            return False

    @staticmethod
    def get_all_records(limit=100, offset=0, search=None, operation_type=None):
        """
        获取所有记录

        Args:
            limit: 每页数量
            offset: 偏移量
            search: 搜索关键词（姓名、员工号）
            operation_type: 操作类型筛选

        Returns:
            list: 记录列表
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # 构建查询
            query = 'SELECT * FROM user_records WHERE 1=1'
            params = []

            if search:
                query += ' AND (userid LIKE ? OR name LIKE ?)'
                params.extend([f'%{search}%', f'%{search}%'])

            if operation_type:
                query += ' AND operation_type = ?'
                params.append(operation_type)

            query += ' ORDER BY created_at DESC LIMIT ? OFFSET ?'
            params.extend([limit, offset])

            cursor.execute(query, params)
            rows = cursor.fetchall()

            records = [dict(row) for row in rows]
            conn.close()

            return records
        except Exception as e:
            logger.error(f"获取记录失败: {e}")
            return []

    @staticmethod
    def get_statistics():
        """
        获取统计数据

        Returns:
            dict: 统计信息
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            # 总记录数
            cursor.execute('SELECT COUNT(*) FROM user_records')
            total_records = cursor.fetchone()[0]

            # 成功记录数
            cursor.execute('SELECT COUNT(*) FROM user_records WHERE status = "success"')
            success_count = cursor.fetchone()[0]

            # 失败记录数
            cursor.execute('SELECT COUNT(*) FROM user_records WHERE status = "failed"')
            failed_count = cursor.fetchone()[0]

            # 按操作类型统计
            cursor.execute('''
                SELECT operation_type, COUNT(*) as count
                FROM user_records
                GROUP BY operation_type
            ''')
            operation_stats = dict(cursor.fetchall())

            # 按门店统计
            cursor.execute('''
                SELECT location, COUNT(*) as count
                FROM user_records
                WHERE status = "success" AND operation_type = "create"
                GROUP BY location
                ORDER BY count DESC
                LIMIT 10
            ''')
            location_stats = [{'location': row[0], 'count': row[1]} for row in cursor.fetchall()]

            # 今日创建数
            cursor.execute('''
                SELECT COUNT(*) FROM user_records
                WHERE DATE(created_at) = DATE('now')
                AND operation_type = "create"
                AND status = "success"
            ''')
            today_created = cursor.fetchone()[0]

            # 最近7天创建数
            cursor.execute('''
                SELECT COUNT(*) FROM user_records
                WHERE DATE(created_at) >= DATE('now', '-7 days')
                AND operation_type = "create"
                AND status = "success"
            ''')
            week_created = cursor.fetchone()[0]

            conn.close()

            return {
                'total_records': total_records,
                'success_count': success_count,
                'failed_count': failed_count,
                'operation_stats': operation_stats,
                'location_stats': location_stats,
                'today_created': today_created,
                'week_created': week_created
            }
        except Exception as e:
            logger.error(f"获取统计数据失败: {e}")
            return {}

    @staticmethod
    def get_total_count(search=None, operation_type=None):
        """获取记录总数"""
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            query = 'SELECT COUNT(*) FROM user_records WHERE 1=1'
            params = []

            if search:
                query += ' AND (userid LIKE ? OR name LIKE ?)'
                params.extend([f'%{search}%', f'%{search}%'])

            if operation_type:
                query += ' AND operation_type = ?'
                params.append(operation_type)

            cursor.execute(query, params)
            count = cursor.fetchone()[0]
            conn.close()

            return count
        except Exception as e:
            logger.error(f"获取记录总数失败: {e}")
            return 0

    @staticmethod
    def add_approval_request(userid, name, email, mobile, location, department_id,
                           is_leader=0, request_type='create', created_by=None):
        """
        添加审批请求

        Args:
            userid: 员工号
            name: 姓名
            email: 邮箱
            mobile: 手机号
            location: 门店位置
            department_id: 部门ID
            is_leader: 是否为部门负责人 (0=否, 1=是)
            request_type: 请求类型 (create/update)
            created_by: 创建者（IP地址或来源）

        Returns:
            int: 新创建的请求ID，失败返回None
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            cursor.execute('''
                INSERT INTO approval_requests
                (userid, name, email, mobile, location, department_id, is_leader, request_type, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (userid, name, email, mobile, location, department_id, is_leader, request_type, created_by))

            request_id = cursor.lastrowid
            conn.commit()
            conn.close()

            logger.info(f"添加审批请求成功: request_id={request_id}, userid={userid}, is_leader={is_leader}")
            return request_id
        except Exception as e:
            logger.error(f"添加审批请求失败: {e}")
            return None

    @staticmethod
    def get_approval_requests(status=None, limit=100, offset=0):
        """
        获取审批请求列表

        Args:
            status: 审批状态过滤 (pending/approved/rejected)
            limit: 每页数量
            offset: 偏移量

        Returns:
            list: 审批请求列表
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            query = 'SELECT * FROM approval_requests WHERE 1=1'
            params = []

            if status:
                query += ' AND approval_status = ?'
                params.append(status)

            query += ' ORDER BY created_at DESC LIMIT ? OFFSET ?'
            params.extend([limit, offset])

            cursor.execute(query, params)
            rows = cursor.fetchall()

            requests = [dict(row) for row in rows]
            conn.close()

            return requests
        except Exception as e:
            logger.error(f"获取审批请求列表失败: {e}")
            return []

    @staticmethod
    def get_approval_request(request_id):
        """
        获取单个审批请求

        Args:
            request_id: 请求ID

        Returns:
            dict: 审批请求详情
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute('SELECT * FROM approval_requests WHERE id = ?', (request_id,))
            row = cursor.fetchone()
            conn.close()

            return dict(row) if row else None
        except Exception as e:
            logger.error(f"获取审批请求失败: {e}")
            return None

    @staticmethod
    def update_approval_request(request_id, approval_status, approved_by,
                               approval_note=None, wecom_result=None):
        """
        更新审批请求状态

        Args:
            request_id: 请求ID
            approval_status: 审批状态 (approved/rejected)
            approved_by: 审批人
            approval_note: 审批备注
            wecom_result: 企业微信API返回结果（JSON字符串）

        Returns:
            bool: 是否成功
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            cursor.execute('''
                UPDATE approval_requests
                SET approval_status = ?,
                    approved_at = CURRENT_TIMESTAMP,
                    approved_by = ?,
                    approval_note = ?,
                    wecom_result = ?
                WHERE id = ?
            ''', (approval_status, approved_by, approval_note, wecom_result, request_id))

            conn.commit()
            conn.close()

            logger.info(f"更新审批请求成功: request_id={request_id}, status={approval_status}")
            return True
        except Exception as e:
            logger.error(f"更新审批请求失败: {e}")
            return False

    @staticmethod
    def get_approval_statistics():
        """
        获取审批统计数据

        Returns:
            dict: 统计信息
        """
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()

            # 待审批数量
            cursor.execute('SELECT COUNT(*) FROM approval_requests WHERE approval_status = "pending"')
            pending_count = cursor.fetchone()[0]

            # 已批准数量
            cursor.execute('SELECT COUNT(*) FROM approval_requests WHERE approval_status = "approved"')
            approved_count = cursor.fetchone()[0]

            # 已拒绝数量
            cursor.execute('SELECT COUNT(*) FROM approval_requests WHERE approval_status = "rejected"')
            rejected_count = cursor.fetchone()[0]

            # 今日待审批
            cursor.execute('''
                SELECT COUNT(*) FROM approval_requests
                WHERE DATE(created_at) = DATE('now')
                AND approval_status = "pending"
            ''')
            today_pending = cursor.fetchone()[0]

            conn.close()

            return {
                'pending_count': pending_count,
                'approved_count': approved_count,
                'rejected_count': rejected_count,
                'today_pending': today_pending,
                'total_count': pending_count + approved_count + rejected_count
            }
        except Exception as e:
            logger.error(f"获取审批统计数据失败: {e}")
            return {}


# 初始化数据库
Database.init_db()
