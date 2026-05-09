import json
import os
import queue
import threading
import time

from flask import Flask, jsonify, request, Response, send_from_directory

import database
import ir_controller
import scheduler
from config import PRESETS_DIR, LIRCD_CONFIGS_DIR

app = Flask(__name__, static_folder='static', static_url_path='')


# ── Static ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


# ── Remotes ───────────────────────────────────────────────────────────────────

@app.route('/api/remotes', methods=['GET'])
def list_remotes():
    return jsonify(database.get_remotes())


@app.route('/api/remotes', methods=['POST'])
def create_remote():
    data = request.get_json()
    name = data.get('name', '').strip()
    if not name:
        return jsonify({'error': '名称不能为空'}), 400
    try:
        rid = database.create_remote(name, data.get('description', ''))
    except Exception as e:
        return jsonify({'error': str(e)}), 409
    return jsonify({'id': rid}), 201


@app.route('/api/remotes/<int:rid>', methods=['DELETE'])
def delete_remote(rid):
    remote = database.get_remote(rid)
    if not remote:
        return jsonify({'error': '不存在'}), 404
    ir_controller.delete_remote_conf(remote['name'])
    database.delete_remote(rid)
    return jsonify({'ok': True})


# ── Buttons ───────────────────────────────────────────────────────────────────

@app.route('/api/remotes/<int:rid>/buttons', methods=['GET'])
def list_buttons(rid):
    return jsonify(database.get_buttons(rid))


@app.route('/api/remotes/<int:rid>/buttons', methods=['POST'])
def create_button(rid):
    data = request.get_json()
    name = data.get('name', '').strip()
    label = data.get('label', '').strip()
    if not name or not label:
        return jsonify({'error': '名称和标签不能为空'}), 400
    try:
        bid = database.create_button(
            rid, name, label,
            data.get('row', 0), data.get('col', 0),
            data.get('color', '#4a90d9'),
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 409
    return jsonify({'id': bid}), 201


@app.route('/api/buttons/<int:bid>', methods=['PUT'])
def update_button(bid):
    data = request.get_json()
    database.update_button(bid, **data)
    return jsonify({'ok': True})


@app.route('/api/buttons/<int:bid>', methods=['DELETE'])
def delete_button(bid):
    database.delete_button(bid)
    return jsonify({'ok': True})


# ── IR Send ───────────────────────────────────────────────────────────────────

@app.route('/api/buttons/<int:bid>/send', methods=['POST'])
def send_button(bid):
    btn = database.get_button(bid)
    if not btn:
        return jsonify({'error': '按键不存在'}), 404
    remote = database.get_remote(btn['remote_id'])
    try:
        ir_controller.send_ir(remote['name'], btn['name'])
        return jsonify({'ok': True})
    except RuntimeError as e:
        return jsonify({'error': str(e)}), 500


# ── Learn (SSE) ───────────────────────────────────────────────────────────────

@app.route('/api/remotes/<int:rid>/learn', methods=['POST'])
def learn(rid):
    remote = database.get_remote(rid)
    if not remote:
        return jsonify({'error': '遥控器不存在'}), 404

    data = request.get_json()
    button_name = data.get('name', '').strip()
    button_label = data.get('label', '').strip()
    if not button_name or not button_label:
        return jsonify({'error': '按键名称和标签不能为空'}), 400

    q = queue.Queue()

    def callback(event, payload):
        q.put((event, payload))

    ir_controller.learn_button(callback)

    def stream():
        yield _sse('waiting', {'message': '请按下遥控器按键...'})
        while True:
            try:
                event, payload = q.get(timeout=16)
            except queue.Empty:
                yield _sse('error', {'message': '超时未捕获到信号'})
                return

            if event == 'waiting':
                yield _sse('waiting', {'message': '请按下遥控器按键...'})
            elif event == 'captured':
                raw_codes = payload
                # Save to DB (create or update button)
                existing = next(
                    (b for b in database.get_buttons(rid) if b['name'] == button_name), None)
                if existing:
                    bid = existing['id']
                else:
                    bid = database.create_button(rid, button_name, button_label)
                ir_controller.append_button_to_conf(remote['name'], button_name, raw_codes)
                yield _sse('captured', {'message': '学习成功', 'button_id': bid,
                                        'raw_codes': raw_codes})
                return
            elif event == 'error':
                yield _sse('error', {'message': payload})
                return

    return Response(stream(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


def _sse(event, data):
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


# ── Export / Import ───────────────────────────────────────────────────────────

@app.route('/api/remotes/<int:rid>/export', methods=['GET'])
def export_remote(rid):
    remote = database.get_remote(rid)
    if not remote:
        return jsonify({'error': '不存在'}), 404
    buttons = database.get_buttons(rid)
    result = {
        'name': remote['name'],
        'description': remote['description'],
        'buttons': [],
    }
    for btn in buttons:
        raw_codes = ir_controller.read_raw_codes_from_conf(remote['name'], btn['name'])
        result['buttons'].append({
            'name': btn['name'],
            'label': btn['label'],
            'row': btn['row'],
            'col': btn['col'],
            'color': btn['color'],
            'raw_codes': raw_codes,
        })
    return jsonify(result)


@app.route('/api/remotes/import', methods=['POST'])
def import_remote():
    data = request.get_json()
    return _load_remote_data(data)


# ── Presets ───────────────────────────────────────────────────────────────────

@app.route('/api/presets', methods=['GET'])
def list_presets():
    presets = []
    for fname in sorted(os.listdir(PRESETS_DIR)):
        if fname.endswith('.json'):
            path = os.path.join(PRESETS_DIR, fname)
            with open(path) as f:
                d = json.load(f)
            presets.append({'file': fname[:-5], 'name': d.get('name', fname[:-5]),
                            'description': d.get('description', '')})
    return jsonify(presets)


@app.route('/api/presets/<name>/load', methods=['POST'])
def load_preset(name):
    path = os.path.join(PRESETS_DIR, f'{name}.json')
    if not os.path.exists(path):
        return jsonify({'error': '预设不存在'}), 404
    with open(path) as f:
        data = json.load(f)
    return _load_remote_data(data)


def _load_remote_data(data):
    name = data.get('name', '').strip()
    if not name:
        return jsonify({'error': '缺少 name 字段'}), 400
    try:
        rid = database.create_remote(name, data.get('description', ''))
    except Exception as e:
        return jsonify({'error': str(e)}), 409

    buttons_conf = []
    for btn in data.get('buttons', []):
        bid = database.create_button(
            rid, btn['name'], btn['label'],
            btn.get('row', 0), btn.get('col', 0),
            btn.get('color', '#4a90d9'),
        )
        if btn.get('raw_codes'):
            buttons_conf.append({'name': btn['name'], 'raw_codes': btn['raw_codes']})

    if buttons_conf:
        remote = database.get_remote(rid)
        ir_controller.write_lircd_conf(remote['name'], buttons_conf)

    return jsonify({'id': rid, 'name': name}), 201


# ── Schedules ─────────────────────────────────────────────────────────────────

@app.route('/api/schedules', methods=['GET'])
def list_schedules():
    return jsonify(database.get_schedules())


@app.route('/api/schedules', methods=['POST'])
def create_schedule():
    data = request.get_json()
    sid = database.create_schedule(
        data['remote_id'], data['button_id'],
        data['cron_expr'], data.get('label', ''),
    )
    s = database.get_schedule(sid)
    scheduler.add_job(s)
    return jsonify({'id': sid}), 201


@app.route('/api/schedules/<int:sid>', methods=['PUT'])
def update_schedule(sid):
    data = request.get_json()
    database.update_schedule(sid, **data)
    scheduler.remove_job(sid)
    s = database.get_schedule(sid)
    if s:
        scheduler.add_job(s)
    return jsonify({'ok': True})


@app.route('/api/schedules/<int:sid>', methods=['DELETE'])
def delete_schedule(sid):
    scheduler.remove_job(sid)
    database.delete_schedule(sid)
    return jsonify({'ok': True})


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    database.init_db()
    scheduler.start()
    try:
        app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
    finally:
        scheduler.shutdown()
