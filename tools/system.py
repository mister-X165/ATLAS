import datetime

import psutil

from core.agent_loader import root

TOOL = dict(
    name="status",
    risk="read",
    keys="ресурс статус нагрузк память",
    help="нагрузка системы",
)


def run(args):
    m = psutil.virtual_memory()
    return f"{datetime.datetime.now():%d.%m.%Y  %H:%M}\nCPU  {psutil.cpu_percent(0.25)}%\nОЗУ  {m.used / 2**30:.1f} из {m.total / 2**30:.1f} ГиБ\nДоступно на {root.drive}  {psutil.disk_usage(str(root)).free / 2**30:.1f} ГиБ"
