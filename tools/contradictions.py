from tools.case import run as case

TOOL = {
    "name": "contradictions",
    "risk": "read",
    "keys": "противоречия contradictions",
    "help": "противоречия и гипотезы активного кейса",
}


def run(args):
    return case("contradictions")
