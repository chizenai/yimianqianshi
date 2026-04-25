import sys
import sqlite3
import csv
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QSpinBox, QDateEdit, QComboBox,
    QListWidget, QListWidgetItem, QGroupBox, QFrame, QScrollArea,
    QGridLayout, QMessageBox, QFileDialog, QSplitter, QCheckBox
)
from PyQt6.QtCore import Qt, QDate, QTimer
from PyQt6.QtGui import QFont


class DatabaseManager:
    def __init__(self, db_name="work_records.db"):
        self.db_name = db_name
        self._conn = None
        self.init_database()

    def get_connection(self):
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_name, timeout=30.0, check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=30000")
        return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def init_database(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS work_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                rating INTEGER NOT NULL DEFAULT 0,
                task_count INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id INTEGER NOT NULL,
                task_name TEXT,
                status TEXT NOT NULL DEFAULT '待审核',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (record_id) REFERENCES work_records (id)
            )
        ''')
        conn.commit()

    def add_work_record(self, date, rating, task_count, tasks_data):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO work_records (date, rating, task_count) VALUES (?, ?, ?)",
                (date, rating, task_count)
            )
            record_id = cursor.lastrowid
            for task_name, task_status in tasks_data:
                final_task_name = task_name if task_name else ""
                cursor.execute(
                    "INSERT INTO tasks (record_id, task_name, status) VALUES (?, ?, ?)",
                    (record_id, final_task_name, task_status)
                )
            conn.commit()
            return record_id
        except Exception as e:
            conn.rollback()
            raise

    def get_pending_tasks(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT t.id, t.task_name, t.status, wr.date, wr.rating
            FROM tasks t
            JOIN work_records wr ON t.record_id = wr.id
            WHERE t.status = '待审核'
            ORDER BY wr.date DESC, t.id ASC
        ''')
        results = cursor.fetchall()
        return results

    def get_all_tasks(self, filter_date=None, filter_status=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        query = '''
            SELECT t.id, t.task_name, t.status, wr.date, wr.rating
            FROM tasks t
            JOIN work_records wr ON t.record_id = wr.id
            WHERE 1=1
        '''
        params = []
        if filter_date:
            query += " AND wr.date = ?"
            params.append(filter_date)
        if filter_status:
            query += " AND t.status = ?"
            params.append(filter_status)
        query += " ORDER BY wr.date DESC, t.id ASC"
        cursor.execute(query, params)
        results = cursor.fetchall()
        return results

    def update_task_status(self, task_id, status):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise

    def get_statistics(self, filter_date=None):
        if filter_date is None:
            filter_date = datetime.now().strftime("%Y-%m-%d")
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if filter_date == "全部":
            cursor.execute('''
                SELECT COUNT(*) FROM tasks t
                JOIN work_records wr ON t.record_id = wr.id
                WHERE t.status = '已通过'
            ''')
            passed_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM tasks")
            total_tasks = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE status = '待审核'")
            pending_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE status = '已拒绝'")
            rejected_count = cursor.fetchone()[0]
        else:
            cursor.execute('''
                SELECT COUNT(*) FROM tasks t
                JOIN work_records wr ON t.record_id = wr.id
                WHERE wr.date = ? AND t.status = '已通过'
            ''', (filter_date,))
            passed_count = cursor.fetchone()[0]
            cursor.execute('''
                SELECT COUNT(*) FROM tasks t
                JOIN work_records wr ON t.record_id = wr.id
                WHERE wr.date = ?
            ''', (filter_date,))
            total_tasks = cursor.fetchone()[0]
            cursor.execute('''
                SELECT COUNT(*) FROM tasks t
                JOIN work_records wr ON t.record_id = wr.id
                WHERE wr.date = ? AND t.status = '待审核'
            ''', (filter_date,))
            pending_count = cursor.fetchone()[0]
            cursor.execute('''
                SELECT COUNT(*) FROM tasks t
                JOIN work_records wr ON t.record_id = wr.id
                WHERE wr.date = ? AND t.status = '已拒绝'
            ''', (filter_date,))
            rejected_count = cursor.fetchone()[0]
        
        return passed_count, total_tasks, pending_count, rejected_count

    def get_all_dates(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT date FROM work_records ORDER BY date DESC")
        dates = [row[0] for row in cursor.fetchall()]
        return dates

    def get_rating_statistics(self, filter_date=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = '''
            SELECT 
                wr.rating,
                COUNT(DISTINCT wr.id) as work_count,
                COUNT(t.id) as task_count,
                SUM(CASE WHEN t.status = '已通过' THEN 1 ELSE 0 END) as passed_count,
                SUM(CASE WHEN t.status = '已拒绝' THEN 1 ELSE 0 END) as rejected_count,
                SUM(CASE WHEN t.status = '待审核' THEN 1 ELSE 0 END) as pending_count
            FROM work_records wr
            LEFT JOIN tasks t ON wr.id = t.record_id
            WHERE 1=1
        '''
        params = []
        
        if filter_date and filter_date != "全部日期":
            query += " AND wr.date = ?"
            params.append(filter_date)
        
        query += '''
            GROUP BY wr.rating
            ORDER BY wr.rating DESC
        '''
        
        cursor.execute(query, params)
        results = cursor.fetchall()
        
        rating_stats = {}
        for row in results:
            rating, work_count, task_count, passed, rejected, pending = row
            rating_stats[rating] = {
                'work_count': work_count,
                'task_count': task_count,
                'passed': passed,
                'rejected': rejected,
                'pending': pending
            }
        
        return rating_stats

    def get_task_count_statistics(self, filter_date=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = '''
            SELECT 
                wr.date,
                wr.task_count,
                COUNT(DISTINCT wr.id) as work_count,
                SUM(CASE WHEN t.status = '已通过' THEN 1 ELSE 0 END) as passed_count,
                SUM(CASE WHEN t.status = '已拒绝' THEN 1 ELSE 0 END) as rejected_count,
                SUM(CASE WHEN t.status = '待审核' THEN 1 ELSE 0 END) as pending_count
            FROM work_records wr
            LEFT JOIN tasks t ON wr.id = t.record_id
            WHERE 1=1
        '''
        params = []
        
        if filter_date and filter_date != "全部日期":
            query += " AND wr.date = ?"
            params.append(filter_date)
        
        query += '''
            GROUP BY wr.date, wr.task_count
            ORDER BY wr.date DESC, wr.task_count ASC
        '''
        
        cursor.execute(query, params)
        results = cursor.fetchall()
        
        date_stats = {}
        for row in results:
            date, task_count, work_count, passed, rejected, pending = row
            if date not in date_stats:
                date_stats[date] = {}
            date_stats[date][task_count] = {
                'work_count': work_count,
                'passed': passed,
                'rejected': rejected,
                'pending': pending
            }
        
        return date_stats

    def delete_tasks(self, task_ids):
        if not task_ids:
            return
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            placeholders = ','.join(['?' for _ in task_ids])
            
            cursor.execute(f'''
                SELECT DISTINCT record_id FROM tasks WHERE id IN ({placeholders})
            ''', task_ids)
            record_ids = [row[0] for row in cursor.fetchall()]
            
            cursor.execute(f'''
                DELETE FROM tasks WHERE id IN ({placeholders})
            ''', task_ids)
            
            for record_id in record_ids:
                cursor.execute('''
                    SELECT COUNT(*) FROM tasks WHERE record_id = ?
                ''', (record_id,))
                task_count = cursor.fetchone()[0]
                
                if task_count == 0:
                    cursor.execute('''
                        DELETE FROM work_records WHERE id = ?
                    ''', (record_id,))
            
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise

    def export_to_csv(self, file_path, filter_date=None, filter_status=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = '''
            SELECT wr.id, wr.date, wr.rating, t.id, t.task_name, t.status
            FROM tasks t
            JOIN work_records wr ON t.record_id = wr.id
            WHERE 1=1
        '''
        params = []
        
        if filter_date and filter_date != "全部日期":
            query += " AND wr.date = ?"
            params.append(filter_date)
        if filter_status and filter_status != "全部状态":
            query += " AND t.status = ?"
            params.append(filter_status)
        
        query += " ORDER BY wr.date DESC, t.id ASC"
        cursor.execute(query, params)
        data = cursor.fetchall()
        
        with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['记录ID', '日期', '星级', '任务ID', '任务名称', '状态'])
            for row in data:
                writer.writerow(row)


class ShadowFrame(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameStyle(QFrame.Shape.StyledPanel | QFrame.Shadow.Raised)
        self.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 2px solid #333333;
                border-radius: 8px;
            }
        """)


class CardWidget(QWidget):
    def __init__(self, task_id, task_name, status, date, rating, show_checkbox=False, parent=None):
        super().__init__(parent)
        self.task_id = task_id
        self.task_name = task_name
        self.status = status
        self.date = date
        self.rating = rating
        self.show_checkbox = show_checkbox
        self.checkbox = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        if self.show_checkbox:
            self.checkbox = QCheckBox()
            self.checkbox.setStyleSheet("""
                QCheckBox::indicator {
                    width: 20px;
                    height: 20px;
                }
            """)
            layout.addWidget(self.checkbox)
        
        frame = ShadowFrame(self)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(15, 15, 15, 15)
        
        header_layout = QHBoxLayout()
        date_label = QLabel(f"📅 {self.date}")
        date_label.setFont(QFont("Microsoft YaHei", 10))
        header_layout.addWidget(date_label)
        header_layout.addStretch()
        
        status_color = {
            '待审核': '#f39c12',
            '已通过': '#27ae60',
            '已拒绝': '#e74c3c'
        }.get(self.status, '#333333')
        
        status_label = QLabel(f"● {self.status}")
        status_label.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        status_label.setStyleSheet(f"color: {status_color};")
        header_layout.addWidget(status_label)
        
        frame_layout.addLayout(header_layout)
        
        task_label = QLabel(f"📝 {self.task_name}")
        task_label.setFont(QFont("Microsoft YaHei", 11))
        task_label.setWordWrap(True)
        frame_layout.addWidget(task_label)
        
        stars = "⭐" * self.rating + "☆" * (5 - self.rating) if self.rating > 0 else "☆☆☆☆☆"
        rating_label = QLabel(f"评级: {stars} ({self.rating}/5)")
        rating_label.setFont(QFont("Microsoft YaHei", 10))
        frame_layout.addWidget(rating_label)
        
        layout.addWidget(frame)
    
    def is_checked(self):
        if self.checkbox:
            return self.checkbox.isChecked()
        return False
    
    def set_checked(self, checked):
        if self.checkbox:
            self.checkbox.setChecked(checked)
    
    def get_task_id(self):
        return self.task_id


class WorkRecorderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = DatabaseManager()
        self.task_widgets = []  # 存储 (task_name_input, status_combo) 元组
        self.init_ui()
        self.refresh_all()
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_statistics)
        self.timer.start(5000)

    def closeEvent(self, event):
        self.timer.stop()
        if hasattr(self, 'db') and self.db:
            self.db.close()
        event.accept()

    def init_ui(self):
        self.setWindowTitle("工作记录器")
        self.setMinimumSize(1200, 800)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f6fa;
            }
            QLabel {
                font-family: 'Microsoft YaHei';
                color: #2c3e50;
            }
            QPushButton {
                font-family: 'Microsoft YaHei';
                background-color: #3498db;
                color: white;
                border: 2px solid #2980b9;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #1f6aa5;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                border-color: #95a5a6;
            }
            QLineEdit, QSpinBox, QDateEdit, QComboBox {
                font-family: 'Microsoft YaHei';
                border: 2px solid #34495e;
                border-radius: 6px;
                padding: 8px;
                background-color: white;
                font-size: 13px;
            }
            QLineEdit:focus, QSpinBox:focus, QDateEdit:focus, QComboBox:focus {
                border-color: #3498db;
            }
            QGroupBox {
                font-family: 'Microsoft YaHei';
                font-weight: bold;
                font-size: 14px;
                color: #2c3e50;
                border: 2px solid #34495e;
                border-radius: 8px;
                margin-top: 16px;
                padding-top: 16px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 8px;
            }
            QScrollArea {
                border: 2px solid #34495e;
                border-radius: 8px;
                background-color: white;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #ecf0f1;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #34495e;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(15, 10, 15, 15)
        main_layout.setSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        left_panel = self.create_left_panel()
        splitter.addWidget(left_panel)
        
        right_panel = self.create_right_panel()
        splitter.addWidget(right_panel)
        
        splitter.setSizes([600, 600])
        main_layout.addWidget(splitter)

    def create_statistics_panel(self):
        group = QGroupBox("📊 数据总览")
        layout = QVBoxLayout(group)
        layout.setContentsMargins(10, 15, 10, 10)
        layout.setSpacing(8)

        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(10)
        filter_layout.addWidget(QLabel("筛选日期:"))
        self.stats_date_filter = QComboBox()
        self.stats_date_filter.setMinimumWidth(150)
        self.stats_date_filter.addItem("全部日期")
        self.stats_date_filter.currentIndexChanged.connect(self.refresh_statistics_with_filter)
        filter_layout.addWidget(self.stats_date_filter)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        row1_layout = QHBoxLayout()
        row1_layout.setSpacing(15)
        
        self.today_passed_label = QLabel("✅ 通过: 0")
        self.today_passed_label.setFont(QFont("Microsoft YaHei", 9))
        self.today_passed_label.setStyleSheet("color: #27ae60; font-weight: bold;")
        row1_layout.addWidget(self.today_passed_label)

        self.total_tasks_label = QLabel("📋 总任务数: 0")
        self.total_tasks_label.setFont(QFont("Microsoft YaHei", 9))
        self.total_tasks_label.setStyleSheet("color: #3498db; font-weight: bold;")
        row1_layout.addWidget(self.total_tasks_label)
        
        row1_layout.addStretch()
        layout.addLayout(row1_layout)

        row2_layout = QHBoxLayout()
        row2_layout.setSpacing(15)
        
        self.pending_label = QLabel("⏳ 待审核: 0")
        self.pending_label.setFont(QFont("Microsoft YaHei", 9))
        self.pending_label.setStyleSheet("color: #f39c12; font-weight: bold;")
        row2_layout.addWidget(self.pending_label)

        self.rejected_label = QLabel("❌ 已拒绝: 0")
        self.rejected_label.setFont(QFont("Microsoft YaHei", 9))
        self.rejected_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        row2_layout.addWidget(self.rejected_label)
        
        row2_layout.addStretch()
        layout.addLayout(row2_layout)

        rating_group = QGroupBox("⭐ 星级统计")
        rating_layout = QVBoxLayout(rating_group)
        rating_layout.setContentsMargins(10, 10, 10, 10)
        rating_layout.setSpacing(5)
        
        self.rating_labels = {}
        for rating in range(5, -1, -1):
            stars = "⭐" * rating + "☆" * (5 - rating) if rating > 0 else "☆☆☆☆☆"
            label = QLabel(f"{stars} ({rating}/5): 0个工作")
            label.setFont(QFont("Microsoft YaHei", 9))
            if rating >= 4:
                label.setStyleSheet("color: #27ae60;")
            elif rating >= 2:
                label.setStyleSheet("color: #f39c12;")
            else:
                label.setStyleSheet("color: #95a5a6;")
            self.rating_labels[rating] = label
            rating_layout.addWidget(label)
        
        layout.addWidget(rating_group)

        return group

    def create_left_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        stats_group = self.create_statistics_panel()
        layout.addWidget(stats_group)

        input_group = QGroupBox("📝 工作录入")
        input_layout = QGridLayout(input_group)
        input_layout.setSpacing(10)

        input_layout.addWidget(QLabel("日期:"), 0, 0)
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        input_layout.addWidget(self.date_edit, 0, 1)

        input_layout.addWidget(QLabel("星级 (0-5):"), 0, 2)
        self.rating_spin = QSpinBox()
        self.rating_spin.setRange(0, 5)
        self.rating_spin.setValue(3)
        input_layout.addWidget(self.rating_spin, 0, 3)

        input_layout.addWidget(QLabel("任务数 (1-5):"), 1, 0)
        self.task_count_spin = QSpinBox()
        self.task_count_spin.setRange(1, 5)
        self.task_count_spin.setValue(1)
        self.task_count_spin.valueChanged.connect(self.update_task_inputs)
        input_layout.addWidget(self.task_count_spin, 1, 1)

        self.tasks_container = QWidget()
        self.tasks_layout = QVBoxLayout(self.tasks_container)
        self.tasks_layout.setContentsMargins(0, 0, 0, 0)
        self.tasks_layout.setSpacing(8)
        self.update_task_inputs()
        input_layout.addWidget(self.tasks_container, 2, 0, 1, 4)

        submit_btn = QPushButton("✅ 提交记录")
        submit_btn.setMinimumHeight(40)
        submit_btn.clicked.connect(self.submit_record)
        input_layout.addWidget(submit_btn, 3, 0, 1, 4)

        layout.addWidget(input_group)

        pending_group = QGroupBox("⏳ 待审核列表")
        pending_layout = QVBoxLayout(pending_group)
        pending_layout.setSpacing(8)

        action_layout = QHBoxLayout()
        pass_all_btn = QPushButton("✅ 全部通过")
        pass_all_btn.setStyleSheet("background-color: #27ae60; border-color: #1e8449;")
        pass_all_btn.clicked.connect(self.pass_all_pending)
        action_layout.addWidget(pass_all_btn)

        reject_all_btn = QPushButton("❌ 全部拒绝")
        reject_all_btn.setStyleSheet("background-color: #e74c3c; border-color: #c0392b;")
        reject_all_btn.clicked.connect(self.reject_all_pending)
        action_layout.addWidget(reject_all_btn)

        pending_layout.addLayout(action_layout)

        self.pending_scroll = QScrollArea()
        self.pending_scroll.setWidgetResizable(True)
        self.pending_container = QWidget()
        self.pending_list_layout = QVBoxLayout(self.pending_container)
        self.pending_list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.pending_scroll.setWidget(self.pending_container)
        pending_layout.addWidget(self.pending_scroll)

        layout.addWidget(pending_group, stretch=1)
        return panel

    def create_right_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        stats_overview_group = QGroupBox("📊 统计概览")
        stats_overview_layout = QVBoxLayout(stats_overview_group)
        
        self.stats_scroll = QScrollArea()
        self.stats_scroll.setWidgetResizable(True)
        self.stats_scroll.setMaximumHeight(200)
        self.stats_container = QWidget()
        self.stats_layout = QVBoxLayout(self.stats_container)
        self.stats_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.stats_scroll.setWidget(self.stats_container)
        stats_overview_layout.addWidget(self.stats_scroll)
        
        layout.addWidget(stats_overview_group)

        filter_group = QGroupBox("🔍 筛选条件")
        filter_layout = QHBoxLayout(filter_group)
        filter_layout.setSpacing(10)

        filter_layout.addWidget(QLabel("按日期:"))
        self.date_filter_combo = QComboBox()
        self.date_filter_combo.setMinimumWidth(150)
        self.date_filter_combo.addItem("全部日期")
        self.date_filter_combo.currentIndexChanged.connect(self.refresh_history)
        filter_layout.addWidget(self.date_filter_combo)

        filter_layout.addWidget(QLabel("按状态:"))
        self.status_filter_combo = QComboBox()
        self.status_filter_combo.setMinimumWidth(120)
        self.status_filter_combo.addItems(["全部状态", "待审核", "已通过", "已拒绝"])
        self.status_filter_combo.currentIndexChanged.connect(self.refresh_history)
        filter_layout.addWidget(self.status_filter_combo)

        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.clicked.connect(self.refresh_history)
        filter_layout.addWidget(refresh_btn)

        export_btn = QPushButton("📤 导出数据")
        export_btn.setStyleSheet("background-color: #9b59b6; border-color: #8e44ad;")
        export_btn.clicked.connect(self.export_data)
        filter_layout.addWidget(export_btn)

        filter_layout.addStretch()
        layout.addWidget(filter_group)

        history_group = QGroupBox("📋 历史记录")
        history_layout = QVBoxLayout(history_group)
        
        action_layout = QHBoxLayout()
        
        self.select_all_checkbox = QCheckBox("全选")
        self.select_all_checkbox.setFont(QFont("Microsoft YaHei", 9))
        self.select_all_checkbox.stateChanged.connect(self.toggle_select_all)
        action_layout.addWidget(self.select_all_checkbox)
        
        delete_selected_btn = QPushButton("🗑️ 删除选中")
        delete_selected_btn.setStyleSheet("background-color: #e74c3c; border-color: #c0392b;")
        delete_selected_btn.clicked.connect(self.delete_selected_tasks)
        action_layout.addWidget(delete_selected_btn)
        
        action_layout.addStretch()
        history_layout.addLayout(action_layout)

        self.history_scroll = QScrollArea()
        self.history_scroll.setWidgetResizable(True)
        self.history_container = QWidget()
        self.history_list_layout = QVBoxLayout(self.history_container)
        self.history_list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.history_scroll.setWidget(self.history_container)
        history_layout.addWidget(self.history_scroll)

        layout.addWidget(history_group)
        return panel

    def update_task_inputs(self):
        for widget in self.task_widgets:
            widget[0].deleteLater()
            widget[1].deleteLater()
            if widget[2]:
                widget[2].deleteLater()
        self.task_widgets.clear()

        count = self.task_count_spin.value()
        for i in range(count):
            task_row = QWidget()
            row_layout = QHBoxLayout(task_row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)
            
            task_input = QLineEdit()
            task_input.setPlaceholderText(f"任务 {i+1} 名称（可选）")
            row_layout.addWidget(task_input, stretch=3)
            
            status_combo = QComboBox()
            status_combo.addItems(['待审核', '已通过', '已拒绝'])
            status_combo.setMinimumWidth(100)
            row_layout.addWidget(status_combo, stretch=1)
            
            self.task_widgets.append((task_input, status_combo, task_row))
            self.tasks_layout.addWidget(task_row)

    def submit_record(self):
        date = self.date_edit.date().toString("yyyy-MM-dd")
        rating = self.rating_spin.value()
        task_count = self.task_count_spin.value()
        
        tasks_data = []
        for task_input, status_combo, _ in self.task_widgets:
            task_name = task_input.text().strip()
            task_status = status_combo.currentText()
            tasks_data.append((task_name, task_status))
        
        try:
            self.db.add_work_record(date, rating, task_count, tasks_data)
            QMessageBox.information(self, "成功", "工作记录已保存！")
            for task_input, status_combo, _ in self.task_widgets:
                task_input.clear()
                status_combo.setCurrentIndex(0)
            self.refresh_all()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败: {str(e)}")

    def refresh_all(self):
        self.refresh_statistics()
        self.refresh_pending()
        self.refresh_dates()
        self.refresh_history()
        self.refresh_stats_overview()

    def refresh_stats_overview(self):
        for i in reversed(range(self.stats_layout.count())):
            self.stats_layout.itemAt(i).widget().setParent(None)
        
        filter_date = self.stats_date_filter.currentText() if hasattr(self, 'stats_date_filter') else None
        
        date_stats = self.db.get_task_count_statistics(filter_date)
        
        if not date_stats:
            empty_label = QLabel("暂无统计数据")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_label.setStyleSheet("color: #7f8c8d; font-size: 12px; padding: 10px;")
            self.stats_layout.addWidget(empty_label)
            return
        
        header_widget = QWidget()
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(5, 5, 5, 5)
        header_layout.setSpacing(5)
        
        date_header = QLabel("日期")
        date_header.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
        date_header.setMinimumWidth(100)
        header_layout.addWidget(date_header)
        
        for tc in range(1, 6):
            tc_label = QLabel(f"{tc}条任务")
            tc_label.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
            tc_label.setMinimumWidth(80)
            tc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header_layout.addWidget(tc_label)
        
        status_header = QLabel("状态统计")
        status_header.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
        status_header.setMinimumWidth(150)
        status_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(status_header)
        
        header_layout.addStretch()
        self.stats_layout.addWidget(header_widget)
        
        for date in sorted(date_stats.keys(), reverse=True):
            stats = date_stats[date]
            
            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(5, 3, 5, 3)
            row_layout.setSpacing(5)
            
            date_label = QLabel(date)
            date_label.setFont(QFont("Microsoft YaHei", 9))
            date_label.setMinimumWidth(100)
            row_layout.addWidget(date_label)
            
            total_passed = 0
            total_rejected = 0
            total_pending = 0
            
            for tc in range(1, 6):
                if tc in stats:
                    tc_stats = stats[tc]
                    work_count = tc_stats['work_count']
                    
                    tc_label = QLabel(f"{work_count}个工作")
                    tc_label.setFont(QFont("Microsoft YaHei", 9))
                    tc_label.setMinimumWidth(80)
                    tc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    
                    if work_count > 0:
                        tc_label.setStyleSheet("color: #3498db; font-weight: bold;")
                    
                    row_layout.addWidget(tc_label)
                    
                    total_passed += tc_stats['passed']
                    total_rejected += tc_stats['rejected']
                    total_pending += tc_stats['pending']
                else:
                    empty_label = QLabel("-")
                    empty_label.setFont(QFont("Microsoft YaHei", 9))
                    empty_label.setMinimumWidth(80)
                    empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    empty_label.setStyleSheet("color: #95a5a6;")
                    row_layout.addWidget(empty_label)
            
            status_text = f"通过:{total_passed} 拒绝:{total_rejected} 待审核:{total_pending}"
            status_label = QLabel(status_text)
            status_label.setFont(QFont("Microsoft YaHei", 9))
            status_label.setMinimumWidth(150)
            status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            status_color = "#333333"
            if total_passed > total_rejected and total_passed > total_pending:
                status_color = "#27ae60"
            elif total_rejected > total_passed and total_rejected > total_pending:
                status_color = "#e74c3c"
            elif total_pending > total_passed and total_pending > total_rejected:
                status_color = "#f39c12"
            
            status_label.setStyleSheet(f"color: {status_color};")
            row_layout.addWidget(status_label)
            
            row_layout.addStretch()
            self.stats_layout.addWidget(row_widget)

    def refresh_statistics(self):
        filter_date = self.stats_date_filter.currentText() if hasattr(self, 'stats_date_filter') else None
        if filter_date == "全部日期":
            filter_date = "全部"
        passed, total_tasks, pending, rejected = self.db.get_statistics(filter_date)
        
        if filter_date == "全部" or filter_date is None:
            self.today_passed_label.setText(f"✅ 通过: {passed}")
        else:
            self.today_passed_label.setText(f"✅ {filter_date} 通过: {passed}")
        
        self.total_tasks_label.setText(f"📋 总任务数: {total_tasks}")
        self.pending_label.setText(f"⏳ 待审核: {pending}")
        self.rejected_label.setText(f"❌ 已拒绝: {rejected}")
        
        if hasattr(self, 'rating_labels'):
            rating_filter = self.stats_date_filter.currentText() if hasattr(self, 'stats_date_filter') else None
            rating_stats = self.db.get_rating_statistics(rating_filter)
            
            for rating in range(5, -1, -1):
                if rating in rating_stats:
                    work_count = rating_stats[rating]['work_count']
                else:
                    work_count = 0
                
                stars = "⭐" * rating + "☆" * (5 - rating) if rating > 0 else "☆☆☆☆☆"
                self.rating_labels[rating].setText(f"{stars} ({rating}/5): {work_count}个工作")
    
    def refresh_statistics_with_filter(self):
        self.refresh_statistics()
        self.refresh_stats_overview()

    def refresh_dates(self):
        current_text = self.date_filter_combo.currentText()
        current_stats_text = self.stats_date_filter.currentText()
        
        self.date_filter_combo.blockSignals(True)
        self.date_filter_combo.clear()
        self.date_filter_combo.addItem("全部日期")
        dates = self.db.get_all_dates()
        self.date_filter_combo.addItems(dates)
        
        index = self.date_filter_combo.findText(current_text)
        if index >= 0:
            self.date_filter_combo.setCurrentIndex(index)
        self.date_filter_combo.blockSignals(False)
        
        self.stats_date_filter.blockSignals(True)
        self.stats_date_filter.clear()
        self.stats_date_filter.addItem("全部日期")
        self.stats_date_filter.addItems(dates)
        
        stats_index = self.stats_date_filter.findText(current_stats_text)
        if stats_index >= 0:
            self.stats_date_filter.setCurrentIndex(stats_index)
        self.stats_date_filter.blockSignals(False)

    def refresh_pending(self):
        for i in reversed(range(self.pending_list_layout.count())):
            self.pending_list_layout.itemAt(i).widget().setParent(None)
        
        pending_tasks = self.db.get_pending_tasks()
        
        if not pending_tasks:
            empty_label = QLabel("暂无待审核任务")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_label.setStyleSheet("color: #7f8c8d; font-size: 14px; padding: 30px;")
            self.pending_list_layout.addWidget(empty_label)
            return
        
        for task in pending_tasks:
            task_id, task_name, status, date, rating = task
            card_container = QWidget()
            card_layout = QVBoxLayout(card_container)
            card_layout.setContentsMargins(5, 5, 5, 5)
            
            frame = ShadowFrame(card_container)
            frame_layout = QVBoxLayout(frame)
            frame_layout.setContentsMargins(10, 10, 10, 10)
            
            header_layout = QHBoxLayout()
            date_label = QLabel(f"📅 {date}")
            date_label.setFont(QFont("Microsoft YaHei", 9))
            header_layout.addWidget(date_label)
            header_layout.addStretch()
            
            status_label = QLabel("● 待审核")
            status_label.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
            status_label.setStyleSheet("color: #f39c12;")
            header_layout.addWidget(status_label)
            frame_layout.addLayout(header_layout)
            
            task_label = QLabel(f"📝 {task_name}")
            task_label.setFont(QFont("Microsoft YaHei", 10))
            task_label.setWordWrap(True)
            frame_layout.addWidget(task_label)
            
            stars = "⭐" * rating + "☆" * (5 - rating) if rating > 0 else "☆☆☆☆☆"
            rating_label = QLabel(f"评级: {stars}")
            rating_label.setFont(QFont("Microsoft YaHei", 9))
            frame_layout.addWidget(rating_label)
            
            btn_layout = QHBoxLayout()
            pass_btn = QPushButton("✅ 通过")
            pass_btn.setStyleSheet("background-color: #27ae60; border-color: #1e8449;")
            pass_btn.clicked.connect(lambda checked, tid=task_id: self.pass_task(tid))
            btn_layout.addWidget(pass_btn)
            
            reject_btn = QPushButton("❌ 拒绝")
            reject_btn.setStyleSheet("background-color: #e74c3c; border-color: #c0392b;")
            reject_btn.clicked.connect(lambda checked, tid=task_id: self.reject_task(tid))
            btn_layout.addWidget(reject_btn)
            
            frame_layout.addLayout(btn_layout)
            card_layout.addWidget(frame)
            self.pending_list_layout.addWidget(card_container)

    def refresh_history(self):
        for i in reversed(range(self.history_list_layout.count())):
            self.history_list_layout.itemAt(i).widget().setParent(None)
        
        filter_date = self.date_filter_combo.currentText()
        filter_status = self.status_filter_combo.currentText()
        
        if filter_date == "全部日期":
            filter_date = None
        if filter_status == "全部状态":
            filter_status = None
        
        tasks = self.db.get_all_tasks(filter_date, filter_status)
        
        stats_frame = ShadowFrame()
        stats_layout = QHBoxLayout(stats_frame)
        stats_layout.setContentsMargins(15, 10, 15, 10)
        stats_layout.setSpacing(20)
        
        if filter_date:
            date_label = QLabel(f"📅 日期: {filter_date}")
            date_label.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
            stats_layout.addWidget(date_label)
        
        passed_count = sum(1 for t in tasks if t[2] == '已通过')
        rejected_count = sum(1 for t in tasks if t[2] == '已拒绝')
        pending_count = sum(1 for t in tasks if t[2] == '待审核')
        total_count = len(tasks)
        
        passed_label = QLabel(f"✅ 通过: {passed_count}")
        passed_label.setFont(QFont("Microsoft YaHei", 10))
        passed_label.setStyleSheet("color: #27ae60; font-weight: bold;")
        stats_layout.addWidget(passed_label)
        
        rejected_label = QLabel(f"❌ 拒绝: {rejected_count}")
        rejected_label.setFont(QFont("Microsoft YaHei", 10))
        rejected_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        stats_layout.addWidget(rejected_label)
        
        pending_label = QLabel(f"⏳ 待审核: {pending_count}")
        pending_label.setFont(QFont("Microsoft YaHei", 10))
        pending_label.setStyleSheet("color: #f39c12; font-weight: bold;")
        stats_layout.addWidget(pending_label)
        
        total_label = QLabel(f"📋 总计: {total_count}")
        total_label.setFont(QFont("Microsoft YaHei", 10))
        total_label.setStyleSheet("color: #3498db; font-weight: bold;")
        stats_layout.addWidget(total_label)
        
        stats_layout.addStretch()
        self.history_list_layout.addWidget(stats_frame)
        
        if not tasks:
            empty_label = QLabel("暂无历史记录")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_label.setStyleSheet("color: #7f8c8d; font-size: 14px; padding: 30px;")
            self.history_list_layout.addWidget(empty_label)
            return
        
        for task in tasks:
            task_id, task_name, status, date, rating = task
            card = CardWidget(task_id, task_name, status, date, rating, show_checkbox=True)
            self.history_list_layout.addWidget(card)

    def pass_task(self, task_id):
        self.db.update_task_status(task_id, "已通过")
        self.refresh_all()

    def reject_task(self, task_id):
        self.db.update_task_status(task_id, "已拒绝")
        self.refresh_all()

    def pass_all_pending(self):
        pending_tasks = self.db.get_pending_tasks()
        if not pending_tasks:
            QMessageBox.information(self, "提示", "没有待审核的任务")
            return
        
        reply = QMessageBox.question(
            self, "确认", f"确定要通过所有 {len(pending_tasks)} 个待审核任务吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            for task in pending_tasks:
                self.db.update_task_status(task[0], "已通过")
            self.refresh_all()
            QMessageBox.information(self, "成功", "所有待审核任务已通过")

    def reject_all_pending(self):
        pending_tasks = self.db.get_pending_tasks()
        if not pending_tasks:
            QMessageBox.information(self, "提示", "没有待审核的任务")
            return
        
        reply = QMessageBox.question(
            self, "确认", f"确定要拒绝所有 {len(pending_tasks)} 个待审核任务吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            for task in pending_tasks:
                self.db.update_task_status(task[0], "已拒绝")
            self.refresh_all()
            QMessageBox.information(self, "成功", "所有待审核任务已拒绝")

    def toggle_select_all(self, state):
        try:
            checked = Qt.CheckState(state) == Qt.CheckState.Checked
        except (TypeError, ValueError):
            checked = bool(state)
        
        for i in range(self.history_list_layout.count()):
            widget = self.history_list_layout.itemAt(i).widget()
            if widget is not None:
                if isinstance(widget, CardWidget):
                    widget.set_checked(checked)
                elif hasattr(widget, 'set_checked') and hasattr(widget, 'is_checked'):
                    widget.set_checked(checked)

    def delete_selected_tasks(self):
        selected_task_ids = []
        for i in range(self.history_list_layout.count()):
            widget = self.history_list_layout.itemAt(i).widget()
            if widget and hasattr(widget, 'is_checked') and widget.is_checked():
                selected_task_ids.append(widget.get_task_id())
        
        if not selected_task_ids:
            QMessageBox.information(self, "提示", "请先选择要删除的任务")
            return
        
        reply = QMessageBox.question(
            self, "确认", f"确定要删除选中的 {len(selected_task_ids)} 个任务吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db.delete_tasks(selected_task_ids)
                QMessageBox.information(self, "成功", f"已删除 {len(selected_task_ids)} 个任务")
                self.refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除失败: {str(e)}")

    def export_data(self):
        filter_date = self.date_filter_combo.currentText()
        filter_status = self.status_filter_combo.currentText()
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出数据",
            f"工作记录_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            "CSV文件 (*.csv)"
        )
        
        if file_path:
            try:
                self.db.export_to_csv(file_path, filter_date, filter_status)
                QMessageBox.information(self, "成功", f"数据已导出到:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")


def main():
    app = QApplication(sys.argv)
    window = WorkRecorderApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
