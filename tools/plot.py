import csv

from core.guard import path

TOOL = dict(
    name="plot",
    risk="write_workspace",
    keys="график диаграмм csv",
    help="файл.csv | столбец X | столбец Y | новый.png",
)


def run(args):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    source, x, y, target = map(str.strip, args.split("|"))
    output = path(target)
    if output.suffix.lower() != ".png" or path(source).suffix.lower() != ".csv":
        raise ValueError(TOOL["help"])
    with path(source).open(encoding="utf-8-sig", newline="") as stream:
        dialect = csv.Sniffer().sniff(stream.read(4096), delimiters=",;\t")
        stream.seek(0)
        rows = csv.DictReader(stream, dialect=dialect)
        values = []
        for i, row in enumerate(rows):
            if i >= 10000:
                raise ValueError("Предел графика 10 000 строк")
            values.append((row[x], float(row[y].replace(",", "."))))
    if not values:
        raise ValueError("Нет данных")
    fig = Figure(figsize=(11, 5), layout="constrained")
    ax = fig.subplots()
    ax.plot([v for _, v in values], color="#cb5726")
    indices = list(range(0, len(values), max(1, len(values) // 8)))
    ax.set_xticks(indices, [values[i][0] for i in indices], rotation=20)
    ax.set(xlabel=x, ylabel=y)
    import io

    buf = io.BytesIO()
    FigureCanvasAgg(fig).print_png(buf)
    with output.open("xb") as stream:
        stream.write(buf.getvalue())
    return f"{output} · {len(values)} строк"
