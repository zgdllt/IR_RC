import sqlite3
import json
from config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS remotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS buttons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                remote_id INTEGER NOT NULL REFERENCES remotes(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                label TEXT NOT NULL,
                row INTEGER DEFAULT 0,
                col INTEGER DEFAULT 0,
                color TEXT DEFAULT '#4a90d9',
                UNIQUE(remote_id, name)
            );

            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                remote_id INTEGER NOT NULL REFERENCES remotes(id) ON DELETE CASCADE,
                button_id INTEGER NOT NULL REFERENCES buttons(id) ON DELETE CASCADE,
                cron_expr TEXT NOT NULL,
                label TEXT,
                enabled INTEGER DEFAULT 1
            );
        ''')


# ── Remotes ──────────────────────────────────────────────────────────────────

def get_remotes():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM remotes ORDER BY created_at')]


def create_remote(name, description=''):
    with get_conn() as conn:
        cur = conn.execute('INSERT INTO remotes (name, description) VALUES (?, ?)', (name, description))
        return cur.lastrowid


def delete_remote(remote_id):
    with get_conn() as conn:
        conn.execute('DELETE FROM remotes WHERE id = ?', (remote_id,))


def get_remote(remote_id):
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM remotes WHERE id = ?', (remote_id,)).fetchone()
        return dict(row) if row else None


# ── Buttons ───────────────────────────────────────────────────────────────────

def get_buttons(remote_id):
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            'SELECT * FROM buttons WHERE remote_id = ? ORDER BY row, col', (remote_id,))]


def create_button(remote_id, name, label, row=0, col=0, color='#4a90d9'):
    with get_conn() as conn:
        cur = conn.execute(
            'INSERT INTO buttons (remote_id, name, label, row, col, color) VALUES (?, ?, ?, ?, ?, ?)',
            (remote_id, name, label, row, col, color))
        return cur.lastrowid


def update_button(button_id, **kwargs):
    allowed = {'label', 'row', 'col', 'color'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    sets = ', '.join(f'{k} = ?' for k in fields)
    with get_conn() as conn:
        conn.execute(f'UPDATE buttons SET {sets} WHERE id = ?', (*fields.values(), button_id))


def delete_button(button_id):
    with get_conn() as conn:
        conn.execute('DELETE FROM buttons WHERE id = ?', (button_id,))


def get_button(button_id):
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM buttons WHERE id = ?', (button_id,)).fetchone()
        return dict(row) if row else None


# ── Schedules ─────────────────────────────────────────────────────────────────

def get_schedules():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute('''
            SELECT s.*, r.name AS remote_name, b.label AS button_label
            FROM schedules s
            JOIN remotes r ON r.id = s.remote_id
            JOIN buttons b ON b.id = s.button_id
            ORDER BY s.id
        ''')]


def create_schedule(remote_id, button_id, cron_expr, label=''):
    with get_conn() as conn:
        cur = conn.execute(
            'INSERT INTO schedules (remote_id, button_id, cron_expr, label) VALUES (?, ?, ?, ?)',
            (remote_id, button_id, cron_expr, label))
        return cur.lastrowid


def update_schedule(schedule_id, **kwargs):
    allowed = {'cron_expr', 'label', 'enabled'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    sets = ', '.join(f'{k} = ?' for k in fields)
    with get_conn() as conn:
        conn.execute(f'UPDATE schedules SET {sets} WHERE id = ?', (*fields.values(), schedule_id))


def delete_schedule(schedule_id):
    with get_conn() as conn:
        conn.execute('DELETE FROM schedules WHERE id = ?', (schedule_id,))


def get_schedule(schedule_id):
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM schedules WHERE id = ?', (schedule_id,)).fetchone()
        return dict(row) if row else None
