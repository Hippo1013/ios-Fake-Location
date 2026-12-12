import ast
from pathlib import Path


TRACK_ROUTES = frozenset({"ZJG_route.txt", "HN_route.txt", "YQ_route.txt"})
TRACK_PACE_SECONDS = (343, 335, 329)
TRACK_PACE_STDDEV = 15
TRACK_PACE_LIMIT = 30


def is_track_route(file_name: str) -> bool:
    return Path(file_name).name in TRACK_ROUTES


def track_pace_label(durations: tuple[int, ...] = TRACK_PACE_SECONDS) -> str:
    splits = (f"{seconds // 60}:{seconds % 60:02d}" for seconds in durations)
    return " → ".join(splits) + " /km"


def parse_route(content):
    tmp = ast.literal_eval("[{}]".format(content))
    for i in tmp:
        i["lat"] = float(i["lat"])
        i["lng"] = float(i["lng"])
    return tmp
