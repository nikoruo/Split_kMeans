#!/usr/bin/env python3
"""Compare the Phase 9 results (v2.0.1) with the v1 seminar results (plan step 9.4).

v1 sources (local only, not in git):
  university/course/Seminaari_180625.pptx: slide 53 (average CI) and slide 54
    (success rate), the tables of the seminar of 18.06.2025.
  university/excels/seminaari_TimeGraphs - KM.xlsx (with an en dash): the v1
    per-iteration logs behind the seminar graphs. The last row of each run
    gives that run's final CI and SSE.
v2 sources: results/final (the raw <Algo>_runs.csv files of the seven jobs and
  report/summary.csv) and the pre-Phase-6 code (commit 3412ed8, the last commit
  before the Phase 6 algorithm changes; see methods.txt): prephase6/ next to
  this script, and for birch1, birch3 and worms_64d the identical earlier runs
  in results/M0 (Intra, Local, Global) and results/M4/6.3-before (bisecting).

Writes comparison.csv and truncation.csv next to this script. Python 3.9+, standard library only.
"""

import csv
import math
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FINAL = REPO / "results" / "final"
PRE6 = HERE / "prephase6"
# Pre-Phase-6 runs of the sets prephase6/ leaves out (seed 20261119): (folder, label) per algorithm.
PRE6_EARLIER = {
    "SKM - Intra": (REPO / "results" / "M0", "M0"),
    "SKM - Local": (REPO / "results" / "M0", "M0"),
    "SKM - Global": (REPO / "results" / "M0", "M0"),
    "Bisecting KM": (REPO / "results" / "M4" / "6.3-before", "M4 6.3-before"),
}
PRE6_EARLIER_SETS = ("birch1", "birch3", "worms_64d")
# The pre-Phase-6 SKM-Global on worms_2d with coordinates truncated to integers as v1 read them.
TRUNCATED_RUNS = HERE / "prephase6-truncated"
SLIDES = REPO / "university" / "course" / "Seminaari_180625.pptx"
LOGS = REPO / "university" / "excels" / "seminaari_TimeGraphs \u2013 KM.xlsx"

DATASETS = (
    "a1", "a2", "a3", "birch1", "birch2", "birch3", "dim032", "dim064", "g2-1-10", "g2-1-20",
    "n1", "n2", "s1", "s2", "s3", "s4", "unbalance", "worms_2d", "worms_64d",
)
ALGORITHMS = ("RKM", "RS", "SKM - Intra", "SKM - Global", "SKM - Local", "Bisecting KM")
# v1 read worms_2d and worms_64d with coordinates truncated to integers, so their v1 SSE is not comparable.
TRUNCATED = {"worms_2d", "worms_64d"}
# Seminar table runs: RKM 3, RS 1, the others 100 (the logs confirm 100 and 1).
SLIDE_RUNS = {"RKM": 3, "RS": 1}
PREFIX = {
    "RKM": "RKM", "RS": "RS", "SKM - Intra": "SKM_Intra", "SKM - Global": "SKM_Global",
    "SKM - Local": "SKM_Local", "Bisecting KM": "Bisecting_KM",
}
SLIDE_DATASET = {
    "A1": "a1", "A2": "a2", "A3": "a3", "S1": "s1", "S2": "s2", "S3": "s3", "S4": "s4",
    "Unbalance": "unbalance", "Birch1": "birch1", "Birch2": "birch2", "Birch3": "birch3",
    "dim032": "dim032", "dim064": "dim064", "n3": "n1", "n6": "n2", "Worms2d": "worms_2d",
    "Worms64d": "worms_64d",
}
LOG_SHEET = {
    "A1": "a1", "A2": "a2", "A3": "a3", "S1": "s1", "S2": "s2", "S3": "s3", "S4": "s4",
    "Unbalanced": "unbalance", "Birch1": "birch1", "Birch2": "birch2", "Birch3": "birch3",
    "D32": "dim032", "Dim064": "dim064", "g2-1-10": "g2-1-10", "g2-1-20": "g2-1-20", "n3": "n1",
    "n6": "n2", "Worms_2d": "worms_2d", "Worms_64d": "worms_64d",
}
LOG_ALGORITHM = {
    "Bisecting": "Bisecting KM", "Global": "SKM - Global", "IntraCluster": "SKM - Intra",
    "LocalRepartition": "SKM - Local", "RandomSwap": "RS", "RKM": "RKM", "R-Kmeans": "RKM",
}
MEASURES = ("success", "ci", "sse")
COMPARISONS = ("v1_v2", "v1_pre6", "pre6_v2")
ALPHA = 0.05
SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DRAWING_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def slide_tables():
    """(dataset, algorithm) -> {'ci': mean CI, 'sr': success %} from slides 53 and 54."""
    values = {}
    with zipfile.ZipFile(SLIDES) as pptx:
        for number, measure in ((53, "ci"), (54, "sr")):
            root = ET.fromstring(pptx.read(f"ppt/slides/slide{number}.xml"))
            tables = list(root.iter(DRAWING_NS + "tbl"))
            if len(tables) != 2:
                raise ValueError(f"slide {number}: expected 2 tables, found {len(tables)}")
            for table in tables:
                rows = [
                    ["".join(t.text or "" for t in cell.iter(DRAWING_NS + "t")).strip()
                     for cell in row.findall(DRAWING_NS + "tc")]
                    for row in table.findall(DRAWING_NS + "tr")
                ]
                for row in rows[1:]:
                    if row[0] not in ALGORITHMS:
                        continue
                    for header, text in zip(rows[0][1:], row[1:]):
                        if text:
                            key = (SLIDE_DATASET[header], row[0])
                            values.setdefault(key, {})[measure] = float(text.rstrip(" %").replace(",", "."))
    return values


def column_number(letters):
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def log_runs():
    """(dataset, algorithm) -> [(final CI, final SSE)] per v1 run, from the raw log sheets."""
    with zipfile.ZipFile(LOGS) as book:
        strings = [
            "".join(t.text or "" for t in item.iter(SHEET_NS + "t"))
            for item in ET.fromstring(book.read("xl/sharedStrings.xml")).iter(SHEET_NS + "si")
        ]
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        paths = {
            sheet.get("name"): "xl/" + targets[sheet.get(REL_ID)].lstrip("/").removeprefix("xl/")
            for sheet in ET.fromstring(book.read("xl/workbook.xml")).iter(SHEET_NS + "sheet")
        }
        result = {}
        for sheet, dataset in LOG_SHEET.items():
            cells = {}
            for cell in ET.fromstring(book.read(paths[sheet])).iter(SHEET_NS + "c"):
                value = cell.find(SHEET_NS + "v")
                if value is None:
                    continue
                letters, row = re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r")).groups()
                text = strings[int(value.text)] if cell.get("t") == "s" else value.text
                cells.setdefault(int(row), {})[column_number(letters)] = text
            for column, name in cells.get(1, {}).items():
                if name not in LOG_ALGORITHM:
                    continue
                if [cells[2].get(column + i) for i in range(3)] != ["ci", "iteration", "sse"]:
                    raise ValueError(f"{sheet}: unexpected header under {name}")
                runs, previous = [], None
                for row in sorted(r for r in cells if r > 2):
                    values = cells[row]
                    if column not in values:
                        continue
                    # A run starts where the iteration (split, swap or repeat count) does not increase.
                    iteration = int(float(values[column + 1]))
                    if previous is None or iteration <= previous:
                        runs.append(None)
                    runs[-1] = (int(float(values[column])), float(values[column + 2]))
                    previous = iteration
                result[(dataset, LOG_ALGORITHM[name])] = runs
        return result


def read_runs(folders):
    """(dataset, algorithm) -> [(CI, SSE)] from the <dataset>/<Algo>_runs.csv files of the folders."""
    result = {}
    for folder in folders:
        for algorithm, prefix in PREFIX.items():
            for path in sorted(folder.glob(f"*/{prefix}_runs.csv")):
                with path.open(encoding="utf-8", newline="") as file:
                    rows = [(int(r["ci"]), float(r["sse"])) for r in csv.DictReader(file, delimiter=";")]
                result.setdefault((path.parent.name, algorithm), []).extend(rows)
    return result


def mean(values):
    return math.fsum(values) / len(values)


def variance(values):
    m = mean(values)
    return math.fsum((x - m) ** 2 for x in values) / (len(values) - 1)


def fisher_exact(a, n1, b, n2):
    """Two-sided Fisher exact test for a/n1 against b/n2 successes."""
    total = a + b
    width = math.comb(n1 + n2, total)

    def probability(x):
        return math.comb(n1, x) * math.comb(n2, total - x) / width

    observed = probability(a)
    low, high = max(0, total - n2), min(n1, total)
    return min(1.0, math.fsum(p for p in map(probability, range(low, high + 1)) if p <= observed * (1 + 1e-9)))


def incomplete_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b) (continued fraction, modified Lentz)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    if x > (a + 1) / (a + b + 2):
        return 1.0 - incomplete_beta(b, a, 1.0 - x)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)) / a
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    f = d
    for m in range(1, 1000):
        delta = 1.0
        for numerator in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            delta = c * d
            f *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return front * f


def welch(x, y):
    """Two-sided Welch t-test p-value for the difference of means."""
    vx, vy = variance(x) / len(x), variance(y) / len(y)
    difference = mean(x) - mean(y)
    if vx + vy == 0:
        return 1.0 if difference == 0 else 0.0
    t = difference / math.sqrt(vx + vy)
    df = (vx + vy) ** 2 / (vx ** 2 / (len(x) - 1) + vy ** 2 / (len(y) - 1))
    return incomplete_beta(df / 2, 0.5, df / (df + t * t))


def holm(pvalues):
    """Holm-adjusted p-values for {key: p}."""
    ordered = sorted(pvalues.items(), key=lambda item: item[1])
    adjusted, running = {}, 0.0
    for rank, (key, p) in enumerate(ordered):
        running = max(running, min(1.0, (len(ordered) - rank) * p))
        adjusted[key] = running
    return adjusted


def tests_for(old, new, with_sse, round_new):
    """p-values of success (Fisher), mean CI and mean SSE (Welch) for two lists of (CI, SSE) runs."""
    old_ci, new_ci = [ci for ci, _ in old], [ci for ci, _ in new]
    result = {
        "success": fisher_exact(old_ci.count(0), len(old), new_ci.count(0), len(new)),
        "ci": welch(old_ci, new_ci),
    }
    if with_sse:
        # The v1 logs hold SSE rounded to integers; compare v2 at the same precision.
        result["sse"] = welch([s for _, s in old], [float(round(s)) if round_new else s for _, s in new])
    return result


def summary(runs):
    if not runs:
        return {"runs": "", "ci": "", "success": "", "sse": ""}
    cis = [ci for ci, _ in runs]
    return {
        "runs": len(runs), "ci": f"{mean(cis):.2f}", "success": f"{100 * cis.count(0) / len(runs):.0f}",
        "sse": f"{mean([s for _, s in runs]):.0f}",
    }


def main():
    slides, logs = slide_tables(), log_runs()
    v2 = read_runs(sorted(p for p in FINAL.iterdir() if p.is_dir() and p.name not in ("report", HERE.name)))
    pre6 = read_runs([PRE6])
    pre6_source = {key: "prephase6" for key in pre6}
    for dataset in PRE6_EARLIER_SETS:
        for algorithm, (folder, label) in PRE6_EARLIER.items():
            if (dataset, algorithm) in pre6:
                raise ValueError(f"{dataset} {algorithm}: pre-Phase-6 runs in two sources")
            path = folder / dataset / f"{PREFIX[algorithm]}_runs.csv"
            with path.open(encoding="utf-8", newline="") as file:
                pre6[(dataset, algorithm)] = [(int(r["ci"]), float(r["sse"])) for r in csv.DictReader(file, delimiter=";")]
            pre6_source[(dataset, algorithm)] = label
    with (FINAL / "report" / "summary.csv").open(encoding="utf-8", newline="") as file:
        report = {(r["dataset"], r["algorithm"]): r for r in csv.DictReader(file, delimiter=";")}
    rows = []
    pvalues = {(c, m): {} for c in COMPARISONS for m in MEASURES}
    for dataset in DATASETS:
        for algorithm in ALGORITHMS:
            key = (dataset, algorithm)
            new, old, middle = v2[key], logs.get(key, []), pre6.get(key, [])
            new_ci = [ci for ci, _ in new]
            check = report[key]
            if (len(new), round(mean(new_ci), 4), round(100 * new_ci.count(0) / len(new), 1)) != (
                    int(check["runs"]), float(check["ci_mean"]), float(check["success_pct"])):
                raise ValueError(f"{key}: raw runs disagree with report/summary.csv")
            expected = 10 if pre6_source.get(key) == "M0" and algorithm == "SKM - Global" else 100
            if middle and len(middle) != expected:
                raise ValueError(f"{key}: expected {expected} pre-Phase-6 runs, found {len(middle)}")
            old_ci = [ci for ci, _ in old]
            slide = slides.get(key)
            if slide is not None:
                v1_source = "slides"
                v1_runs, v1_ci, v1_sr = SLIDE_RUNS.get(algorithm, 100), slide["ci"], slide["sr"]
            elif old:
                v1_source = "logs"
                v1_runs, v1_ci, v1_sr = len(old), mean(old_ci), 100 * old_ci.count(0) / len(old)
            else:
                v1_source, v1_runs, v1_ci, v1_sr = "none", None, None, None
            logs_match = ""
            if old and v1_source == "slides":
                same = (len(old) == v1_runs and round(mean(old_ci), 2) == round(v1_ci, 2)
                        and round(100 * old_ci.count(0) / len(old)) == round(v1_sr))
                logs_match = "yes" if same else "no"
            v1_testable = len(old) >= 2 and logs_match != "no"
            comparable_sse = dataset not in TRUNCATED
            if v1_testable and len(new) >= 2:
                for m, p in tests_for(old, new, comparable_sse, True).items():
                    pvalues[("v1_v2", m)][key] = p
            if v1_testable and middle:
                for m, p in tests_for(old, middle, comparable_sse, True).items():
                    pvalues[("v1_pre6", m)][key] = p
            if middle and len(new) >= 2:
                for m, p in tests_for(middle, new, True, False).items():
                    pvalues[("pre6_v2", m)][key] = p
            v1_log, mid, fin = summary(old), summary(middle), summary(new)
            row = {
                "dataset": dataset, "algorithm": algorithm, "v1_source": v1_source,
                "v1_runs": "" if v1_runs is None else v1_runs,
                "v1_ci_mean": "" if v1_ci is None else f"{v1_ci:.2f}",
                "v1_success_pct": "" if v1_sr is None else f"{v1_sr:.0f}",
                "v1_log_runs": v1_log["runs"], "v1_log_matches_slide": logs_match,
                "v1_log_ci_mean": v1_log["ci"], "v1_log_sse_mean": v1_log["sse"],
                "pre6_source": pre6_source.get(key, ""), "pre6_runs": mid["runs"], "pre6_ci_mean": mid["ci"],
                "pre6_success_pct": mid["success"], "pre6_sse_mean": mid["sse"],
                "v2_runs": fin["runs"], "v2_ci_mean": fin["ci"], "v2_success_pct": fin["success"],
                "v2_sse_mean": fin["sse"], "sse_rel_diff_pct": "",
            }
            if old and comparable_sse:
                base = mean([s for _, s in old])
                row["sse_rel_diff_pct"] = f"{100 * (mean([s for _, s in new]) - base) / base:.4f}"
            rows.append(row)
    adjusted = {k: holm(v) for k, v in pvalues.items()}
    for row in rows:
        key = (row["dataset"], row["algorithm"])
        for comparison in COMPARISONS:
            flags, tested = [], False
            for measure in MEASURES:
                column = f"holm_{measure}_{comparison}"
                row[column] = ""
                if key in pvalues[(comparison, measure)]:
                    tested = True
                    row[column] = f"{adjusted[(comparison, measure)][key]:.3g}"
                    if comparison == "v1_v2":
                        row[f"p_{measure}"] = f"{pvalues[(comparison, measure)][key]:.3g}"
                    if adjusted[(comparison, measure)][key] < ALPHA:
                        flags.append(measure)
                elif comparison == "v1_v2":
                    row[f"p_{measure}"] = ""
            row[f"diff_{comparison}"] = ",".join(flags) if flags else ("none" if tested else "untested")
    fields = [
        "dataset", "algorithm", "v1_source", "v1_runs", "v1_ci_mean", "v1_success_pct", "v1_log_runs",
        "v1_log_matches_slide", "v1_log_ci_mean", "v1_log_sse_mean", "pre6_source", "pre6_runs", "pre6_ci_mean",
        "pre6_success_pct", "pre6_sse_mean", "v2_runs", "v2_ci_mean", "v2_success_pct", "v2_sse_mean",
        "sse_rel_diff_pct", "p_success", "p_ci", "p_sse",
    ]
    for comparison in COMPARISONS:
        fields += [f"holm_{m}_{comparison}" for m in MEASURES] + [f"diff_{comparison}"]
    with (HERE / "comparison.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    counts = {f"{c}/{m}": len(v) for (c, m), v in pvalues.items()}
    print(f"{len(rows)} rows; Holm within each comparison and measure at alpha {ALPHA}; tests: {counts}")
    truncation(logs, pre6)


def truncation(logs, pre6):
    """worms_2d SKM-Global on integer-truncated inputs: separates the input truncation from the code change."""
    path = TRUNCATED_RUNS / "worms_2d" / "SKM_Global_runs.csv"
    with path.open(encoding="utf-8", newline="") as file:
        truncated = [(int(r["ci"]), float(r["sse"])) for r in csv.DictReader(file, delimiter=";")]
    key = ("worms_2d", "SKM - Global")
    pairs = (
        ("v1 (truncated inputs) vs pre-Phase-6 (truncated inputs)", "v1 logs", logs[key],
         "pre-Phase-6 truncated", truncated, True),
        ("pre-Phase-6: truncated vs original inputs", "pre-Phase-6 truncated", truncated,
         "pre-Phase-6 original", pre6[key], False),
    )
    rows = []
    for name, label_a, a, label_b, b, with_sse in pairs:
        p = tests_for(a, b, with_sse, True)
        sa, sb = summary(a), summary(b)
        rows.append({
            "comparison": name, "a": label_a, "a_runs": sa["runs"], "a_ci_mean": sa["ci"],
            "a_success_pct": sa["success"], "a_sse_mean": sa["sse"], "b": label_b, "b_runs": sb["runs"],
            "b_ci_mean": sb["ci"], "b_success_pct": sb["success"], "b_sse_mean": sb["sse"],
            "p_success": f"{p['success']:.3g}", "p_ci": f"{p['ci']:.3g}",
            "p_sse": f"{p['sse']:.3g}" if "sse" in p else "",
        })
    with (HERE / "truncation.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("worms_2d SKM-Global truncation check written to truncation.csv")


if __name__ == "__main__":
    main()
