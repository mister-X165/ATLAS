import ctypes

TOOL = dict(
    name="media",
    risk="execute_cmd",
    keys="музык медиа воспроизведение трек",
    help="пауза | следующий | предыдущий",
)


def run(args):
    key = {"пауза": 0xB3, "следующий": 0xB0, "предыдущий": 0xB1}[args]
    for flags in (0, 2):
        ctypes.windll.user32.keybd_event(key, 0, flags, 0)
    return "Передано медиаплееру: " + args
