from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import database
import ir_controller

_scheduler = BackgroundScheduler(timezone='Asia/Shanghai')


def _make_job_id(schedule_id):
    return f'schedule_{schedule_id}'


def _fire(remote_id, button_id):
    remote = database.get_remote(remote_id)
    button = database.get_button(button_id)
    if remote and button:
        try:
            ir_controller.send_ir(remote['name'], button['name'])
        except Exception as e:
            print(f'[scheduler] send_ir error: {e}')


def _cron_kwargs(cron_expr):
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f'Invalid cron expression: {cron_expr}')
    minute, hour, day, month, day_of_week = parts
    return dict(minute=minute, hour=hour, day=day, month=month, day_of_week=day_of_week)


def add_job(schedule):
    if not schedule['enabled']:
        return
    _scheduler.add_job(
        _fire,
        CronTrigger(**_cron_kwargs(schedule['cron_expr'])),
        id=_make_job_id(schedule['id']),
        args=[schedule['remote_id'], schedule['button_id']],
        replace_existing=True,
    )


def remove_job(schedule_id):
    job_id = _make_job_id(schedule_id)
    if _scheduler.get_job(job_id):
        _scheduler.remove_job(job_id)


def reload_all():
    _scheduler.remove_all_jobs()
    for s in database.get_schedules():
        if s['enabled']:
            add_job(s)


def start():
    _scheduler.start()
    reload_all()


def shutdown():
    _scheduler.shutdown(wait=False)
