from datetime import datetime

TOOL = dict(
    name="time", risk="read", keys="время час дата сегодня", help="дата и время"
)


def run(args):
    return datetime.now().strftime("%d.%m.%Y %H:%M:%S")
