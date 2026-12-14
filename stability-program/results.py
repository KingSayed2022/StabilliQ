"""Results entry, trend charts and retest period / shelf life proposal (ICH Q1E decision tree logic)."""
import math, tempfile
from pathlib import Path
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import *
import db, export

T95 = [6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812]  # one-sided, df 1..10+

def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def failed(test, value):
    if not value: return False
    v = num(value)
    if v is None: return value.strip().lower() in ("does not comply", "fail", "fails")
    lo, hi = num(test["Lower"]), num(test["Upper"])
    return (lo is not None and v < lo) or (hi is not None and v > hi)

def study_list(box):
    studies, old = db.rows("study"), box.currentIndex()
    box.blockSignals(True); box.clear()
    box.addItems([f"{s['product']['Product']} | {s['batch']} | {s['kind']} | {s['start']}" for s in studies])
    box.setCurrentIndex(old if 0 <= old < len(studies) else len(studies) - 1); box.blockSignals(False)
    return studies

def conditions(s):
    return list(dict.fromkeys(p[0] for p in s["plan"] if p[0] != "Initial" and p[1] != "Buffer"))

def stations(s, cond):
    """{station number: [tests]} including the common initial station."""
    return {int(p[1].split()[0]): p[6].split(", ") for p in s["plan"] if p[0] in (cond, "Initial") and p[1] != "Buffer"}

def values(i):
    return {(r["cond"], r["test"], r["stn"]): r["value"] for r in db.rows("result") if r["study"] == i}

def lookup(v, cond, test, stn):
    return v.get((cond, test, stn)) or (v.get(("Initial", test, 0), "") if stn == 0 else "")

def table(s, i, cond):
    st, v = sorted(stations(s, cond)), values(i)
    unit = s["plan"][0][1].split()[1]
    return [["Test", "Specification"] + [f"{n} {unit}" for n in st]] + [
        [t["Test"], t["Specification"]] + [lookup(v, cond, t["Test"], n) for n in st] for t in s["tests"]]

class Results(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self); self.study, self.cond = QComboBox(), QComboBox()
        for w in (self.study, self.cond): lay.addWidget(w)
        self.t = QTableWidget(); lay.addWidget(self.t)
        b = QPushButton("Save results (red = out of specification)"); b.clicked.connect(self.save); lay.addWidget(b)
        self.study.currentIndexChanged.connect(lambda _: self.refresh())
        self.cond.currentIndexChanged.connect(lambda _: self.draw())

    def refresh(self):
        self.studies = study_list(self.study); old = self.cond.currentText()
        self.cond.blockSignals(True); self.cond.clear()
        if self.studies: self.cond.addItems(conditions(self.studies[self.study.currentIndex()]))
        self.cond.setCurrentText(old); self.cond.blockSignals(False); self.draw()

    def draw(self):
        self.t.clear(); self.t.setRowCount(0); self.key = None
        if not self.cond.currentText(): return
        i, cond = self.study.currentIndex(), self.cond.currentText()
        s = self.studies[i]; self.key = (i, cond)
        data = table(s, i, cond); plan = stations(s, cond); self.stn = sorted(plan)
        self.t.setColumnCount(len(data[0])); self.t.setRowCount(len(data) - 1)
        self.t.setHorizontalHeaderLabels(data[0])
        for r, row in enumerate(data[1:]):
            for c, val in enumerate(row):
                item = QTableWidgetItem(val)
                if c < 2 or row[0] not in plan[self.stn[c - 2]]:
                    item.setFlags(Qt.ItemIsEnabled)
                    if c >= 2: item.setBackground(QColor("#dddddd"))
                elif failed(s["tests"][r], val): item.setBackground(QColor("#f4b4b4"))
                self.t.setItem(r, c, item)

    def save(self):
        if not self.key: return
        i, cond = self.key; s = self.studies[i]
        initial = any(p[0] == "Initial" for p in s["plan"])
        data = {(r["study"], r["cond"], r["test"], r["stn"]): r for r in db.rows("result")}
        for r, t in enumerate(s["tests"]):
            for c, n in enumerate(self.stn):
                if not self.t.item(r, c + 2).flags() & Qt.ItemIsEditable: continue
                owner = "Initial" if n == 0 and initial else cond
                data[(i, owner, t["Test"], n)] = {"study": i, "cond": owner, "test": t["Test"], "stn": n,
                                                  "value": self.t.item(r, c + 2).text().strip()}
        db.replace("result", list(data.values())); self.draw()

def fit(points, test):
    """Linear regression; returns (slope, intercept, bound function, month where bound crosses the limit)."""
    n = len(points)
    if n < 3: return None
    xm, ym = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    sxx = sum((x - xm) ** 2 for x, _ in points)
    b = sum((x - xm) * (y - ym) for x, y in points) / sxx; a = ym - b * xm
    se = math.sqrt(sum((y - a - b * x) ** 2 for x, y in points) / (n - 2))
    lo, hi = num(test["Lower"]), num(test["Upper"])
    down = (b < 0 and lo is not None) or hi is None
    limit, sign = (lo, -1) if down else (hi, 1)
    if limit is None: return None
    t = T95[min(n - 2, 10) - 1]
    bound = lambda x: a + b * x + sign * t * se * math.sqrt(1 / n + (x - xm) ** 2 / sxx)
    cross = next((m / 10 for m in range(1201) if sign * (bound(m / 10) - limit) > 0), None)
    return b, a, bound, cross

def chart(name, points, test, f, path):
    pm = QPixmap(700, 360); pm.fill(Qt.white); p = QPainter(pm)
    xmax = max(x for x, _ in points) * 2 or 12
    limits = [v for v in (num(test["Lower"]), num(test["Upper"])) if v is not None]
    ys = [y for _, y in points] + limits + [f[2](0), f[2](xmax)]
    lo, hi = min(ys), max(ys); pad = (hi - lo) * 0.1 or 1; lo, hi = lo - pad, hi + pad
    at = lambda x, y: QPointF(60 + x / xmax * 610, 320 - (y - lo) / (hi - lo) * 280)
    p.drawText(60, 20, f"{name}: blue = fit, dashed = 95% bound, red = limit")
    p.drawLine(at(0, lo), at(xmax, lo)); p.drawLine(at(0, lo), at(0, hi))
    for k in range(5):
        x, y = xmax * k / 4, lo + (hi - lo) * k / 4
        p.drawText(at(x, lo) + QPointF(-8, 16), f"{x:g}"); p.drawText(QPointF(8, at(0, y).y()), f"{y:.2f}")
    p.setPen(QPen(QColor("red")))
    for v in limits: p.drawLine(at(0, v), at(xmax, v))
    p.setPen(QPen(QColor("blue"), 2)); p.drawLine(at(0, f[1]), at(xmax, f[1] + f[0] * xmax))
    p.setPen(QPen(QColor("blue"), 1, Qt.DashLine))
    for k in range(50): p.drawLine(at(xmax * k / 50, f[2](xmax * k / 50)), at(xmax * (k + 1) / 50, f[2](xmax * (k + 1) / 50)))
    p.setPen(QPen(Qt.black))
    for x, y in points: p.drawEllipse(at(x, y), 3, 3)
    p.end(); pm.save(path)

def decide(x, storage, acc, inter, little, stats, support):
    two, one5 = min(2 * x, x + 12), min(1.5 * x, x + 6)
    if storage == "Frozen": return x, "Frozen: outside the decision tree, use long-term data"
    if acc == "No":
        if storage == "Refrigerated":
            y, why = (one5, "up to 1.5X, max X+6") if little or stats else (x + 3, "up to X+3")
        else:
            y, why = (two, "up to 2X, max X+12") if little or stats else (one5, "up to 1.5X, max X+6")
    elif storage == "Refrigerated":
        return x, ("Significant change within 3 months: no extrapolation, consider a shorter period"
                   if "within" in acc else "Significant change at 3-6 months: base on long-term data")
    elif inter != "No":
        return x, "Intermediate shows significant change or is not available: no extrapolation"
    else:
        y, why = (one5, "up to 1.5X, max X+6") if stats else (x + 3, "up to X+3")
    return (y, why) if support else (x, "No supporting data: no extrapolation")

class Extrapolation(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self); form = QFormLayout(); lay.addLayout(form)
        def combo(label, items=()):
            w = QComboBox(); w.addItems(items); form.addRow(label, w); return w
        self.study = combo("Study (stations in months)")
        self.lt, self.acc, self.int = combo("Long-term condition"), combo("Accelerated condition"), combo("Intermediate condition")
        self.storage = combo("Storage", ["Room temperature", "Refrigerated", "Frozen"])
        self.sig = combo("Significant change at accelerated?", ["No", "Yes, within 3 months", "Yes, between 3 and 6 months"])
        self.isig = combo("Significant change at intermediate?", ["Not available", "No", "Yes"])
        self.little = combo("Little/no change and variability (long-term and accelerated)?", ["No", "Yes"])
        self.stats = combo("Use statistical analysis of long-term data?", ["Yes", "No"])
        self.support = combo("Relevant supporting data available?", ["No", "Yes"])
        self.out = QPlainTextEdit(); self.out.setReadOnly(True); lay.addWidget(self.out)
        self.pic = QLabel(); area = QScrollArea(); area.setWidget(self.pic); area.setWidgetResizable(True); lay.addWidget(area)
        for text, slot in [("Suggest significant change from results", self.suggest), ("Evaluate", self.evaluate),
                           ("Summary report (Word / PDF)", self.report)]:
            b = QPushButton(text); b.clicked.connect(lambda _, f=slot: f()); lay.addWidget(b)
        self.study.currentIndexChanged.connect(lambda _: self.refresh())

    def refresh(self):
        self.studies = study_list(self.study); self.out.clear(); self.pic.clear()
        conds = conditions(self.studies[self.study.currentIndex()]) if self.studies else []
        for w in (self.lt, self.acc, self.int):
            old = w.currentText(); w.clear(); w.addItems(["-"] + conds); w.setCurrentText(old)

    def suggest(self):
        if not self.studies: return
        i = self.study.currentIndex(); s = self.studies[i]; v = values(i); found = []
        for cond, box in ((self.acc.currentText(), self.sig), (self.int.currentText(), self.isig)):
            if cond == "-": continue
            seen = [n for n in stations(s, cond) for t in s["tests"] if lookup(v, cond, t["Test"], n)]
            bad = [n for n in stations(s, cond) for t in s["tests"] if failed(t, lookup(v, cond, t["Test"], n))]
            if not seen or max(seen) < 6: continue
            if box is self.isig: box.setCurrentText("Yes" if bad else "No")
            else: box.setCurrentIndex(0 if not bad else 1 if min(bad) <= 3 else 2)
            found.append(f"{cond}: {'out of specification at ' + str(sorted(set(bad))) if bad else 'all within specification'}")
        QMessageBox.information(self, "Confirm the answers", "\n".join(found) or "Not enough results to suggest.")

    def evaluate(self):
        self.result = None
        if not self.studies or self.lt.currentText() == "-": return self.out.setPlainText("Select a study and long-term condition")
        i = self.study.currentIndex(); s = self.studies[i]; v = values(i); cond = self.lt.currentText()
        if s["kind"] != "Stability" or not s["plan"][0][1].endswith("Months"):
            return self.out.setPlainText("Extrapolation applies only to stability studies with stations in months")
        rows, crossings, images, x = [["Test", "Points", "Slope / month", "Bound meets limit (month)"]], [], [], 0
        for k, t in enumerate(s["tests"]):
            raw = {n: lookup(v, cond, t["Test"], n) for n in stations(s, cond)}
            x = max([x] + [n for n, val in raw.items() if val])
            points = sorted((n, num(val)) for n, val in raw.items() if num(val) is not None)
            if t["Type (Numeric/Text)"].lower() != "numeric": continue
            skipped = [val for val in raw.values() if val and num(val) is None]
            f = fit(points, t)
            note = f" (excluded: {', '.join(skipped)})" if skipped else ""
            if not f:
                rows.append([t["Test"], f"{len(points)}{note}", "-", "Cannot evaluate"]); continue
            rows.append([t["Test"], f"{len(points)}{note}", f"{f[0]:.4f}", f[3] if f[3] is not None else "Beyond 120"])
            if f[3] is not None: crossings.append((f[3], t["Test"]))
            path = str(Path(tempfile.gettempdir()) / f"trend_{i}_{k}.png")
            chart(t["Test"], points, t, f, path); images.append(path)
        if not x: return self.out.setPlainText("No long-term results entered")
        stats = self.stats.currentText() == "Yes" and bool(images)
        y, why = decide(x, self.storage.currentText(), self.sig.currentText(), self.isig.currentText(),
                        self.little.currentText() == "Yes", stats, self.support.currentText() == "Yes")
        if stats and crossings and min(crossings)[0] < y:
            y, why = min(crossings)[0], why + f"; limited by regression of {min(crossings)[1]}"
        answers = [["Question", "Answer"], ["Long-term condition", cond], ["Storage", self.storage.currentText()],
                   ["Significant change, accelerated", self.sig.currentText()], ["Significant change, intermediate", self.isig.currentText()],
                   ["Little change and variability", self.little.currentText()], ["Statistics used", "Yes" if stats else "No"],
                   ["Supporting data", self.support.currentText()]]
        term = "retest period" if s["product"].get("Material type (API/Intermediate)", "").upper() == "API" else "shelf life / hold period"
        text = f"Long-term data X = {x} months\nProposed {term}: {math.floor(y)} months (subject to QA review)\nReason: {why}"
        self.result = (s, i, answers, rows, text, images)
        self.out.setPlainText(text + "\n\n" + "\n".join("  |  ".join(map(str, r)) for r in rows))
        if images:
            pics = [QPixmap(p) for p in images]
            sheet = QPixmap(700, 360 * len(pics)); sheet.fill(Qt.white); painter = QPainter(sheet)
            for k, p in enumerate(pics): painter.drawPixmap(0, 360 * k, p)
            painter.end(); self.pic.setPixmap(sheet)

    def report(self):
        self.evaluate()
        if not self.result: return
        s, i, answers, rows, text, images = self.result
        path, _ = QFileDialog.getSaveFileName(self, "Save", f"Summary_{s['batch']}.docx", "Word (*.docx);;PDF (*.pdf)")
        if not path: return
        sections = [(f"Results: {c}", table(s, i, c)) for c in conditions(s)]
        sections += [("Decision inputs", answers), ("Regression", rows), ("Proposal", [[line] for line in text.split("\n")])]
        try: export.write(path, f"Stability summary - {s['product']['Product']} {s['batch']}", sections, images)
        except OSError as e: QMessageBox.warning(self, "Not saved", str(e))
