import calendar, sys
from datetime import date, datetime, timedelta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import *
import db, export, track, results, branding

MASTERS = {
    "Products": ["Spec no.", "Product", "Material type (API/Intermediate)", "Stage", "Market", "Grade", "Pack", "Unit"],
    "Tests": ["Spec no.", "Test", "Type (Numeric/Text)", "Specification", "Lower", "Upper", "Qty per test"],
    "Conditions": ["Code", "Name", "Condition", "Stations"],
    "Schedule Rules": ["Study type", "Condition", "From stn", "To stn", "Pull window ±", "Window unit",
                       "Analysis start (days)", "Analysis complete (days)",
                       "Due soon (days)"],
    "Batch Types": ["Batch type"],
}
ICH = [("LT", "Long term", "25±2°C / 60±5% RH", "0,3,6,9,12,18,24,36,48,60"),
       ("INT", "Intermediate", "30±2°C / 65±5% RH", "0,6,9,12"),
       ("ACC", "Accelerated", "40±2°C / 75±5% RH", "0,3,6")]

def button(layout, text, slot):
    b = QPushButton(text); b.clicked.connect(slot); layout.addWidget(b)

def grid(headers):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return t

def put(t, r, c, value, check=None):
    item = QTableWidgetItem(str(value))
    if check is not None:
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked if check else Qt.Unchecked)
    t.setItem(r, c, item)

class Master(QWidget):
    def __init__(self, name):
        super().__init__()
        self.name, self.cols = name, MASTERS[name]
        lay = QVBoxLayout(self); self.t = grid(self.cols); lay.addWidget(self.t)
        bar = QHBoxLayout(); lay.addLayout(bar)
        button(bar, "Add row", lambda: self.add({}))
        button(bar, "Delete row", lambda: self.t.removeRow(self.t.currentRow()))
        button(bar, "Save", self.save)
        if name == "Conditions":
            button(bar, "Load ICH examples", self.examples)
        for row in db.rows(name): self.add(row)

    def add(self, row):
        r = self.t.rowCount(); self.t.insertRow(r)
        for c, col in enumerate(self.cols): put(self.t, r, c, row.get(col, ""))

    def examples(self):
        have = {x["Code"] for x in self.read()}
        for row in ICH:
            if row[0] not in have: self.add(dict(zip(self.cols, row)))

    def read(self):
        out = [{col: (self.t.item(r, c).text().strip() if self.t.item(r, c) else "")
                for c, col in enumerate(self.cols)} for r in range(self.t.rowCount())]
        return [x for x in out if any(x.values())]

    def save(self):
        data = self.read()
        try:
            if any(not x[self.cols[0]] for x in data): raise ValueError(f"{self.cols[0]} is required")
            if self.name in ("Products", "Conditions"):
                keys = [x[self.cols[0]] for x in data]
                if len(keys) != len(set(keys)): raise ValueError(f"Duplicate {self.cols[0]}")
            for x in data:
                if self.name == "Tests" and float(x["Qty per test"]) <= 0: raise ValueError("Qty must be above 0")
                if self.name == "Conditions" and x["Stations"]: [int(s) for s in x["Stations"].split(",")]
        except ValueError as e:
            return QMessageBox.warning(self, "Check", str(e))
        db.replace(self.name, data)
        QMessageBox.information(self, "Saved", f"{self.name} saved")

class Study(QWidget):
    def __init__(self, saved):
        super().__init__()
        self.saved, self.stations = saved, []
        lay = QVBoxLayout(self); form = QFormLayout(); lay.addLayout(form)
        self.kind, self.product, self.btype = QComboBox(), QComboBox(), QComboBox()
        self.kind.addItems(["Stability", "Hold time"])
        self.batch = QLineEdit()
        self.start = QLineEdit(datetime.now().strftime("%Y-%m-%d %H:%M"))
        self.stn = QLineEdit("0,3,6,9,12,18,24,36,48,60")
        self.unit = QComboBox(); self.unit.addItems(["Months", "Days", "Hours"])
        self.buffer, self.labels = QSpinBox(), QSpinBox()
        self.buffer.setValue(2); self.labels.setRange(1, 20); self.labels.setValue(2)
        for label, w in [("Study type", self.kind), ("Product (spec no.)", self.product), ("Batch no.", self.batch),
                         ("Batch type", self.btype), ("Start (YYYY-MM-DD HH:MM)", self.start),
                         ("Stations", self.stn), ("Station unit", self.unit),
                         ("Buffer packs per condition", self.buffer), ("Labels per pack", self.labels)]:
            form.addRow(label, w)
        button(lay, "1. Load station and test grids", self.load)
        self.cg, self.tg = grid(["Condition"]), grid(["Test"])
        lay.addWidget(QLabel("Condition × station")); lay.addWidget(self.cg)
        lay.addWidget(QLabel("Test × station")); lay.addWidget(self.tg)
        button(lay, "2. Calculate and save study", self.save)

    def refresh(self):
        for box, values in [(self.product, [p["Spec no."] for p in db.rows("Products")]),
                            (self.btype, [b["Batch type"] for b in db.rows("Batch Types")])]:
            old = box.currentText(); box.clear(); box.addItems(values); box.setCurrentText(old)

    def load(self):
        try:
            self.stations = sorted({int(s) for s in self.stn.text().split(",")})
            if self.stations[0] < 0: raise ValueError
        except ValueError:
            return QMessageBox.warning(self, "Check", "Stations must be whole numbers, e.g. 0,3,6")
        self.conds = db.rows("Conditions")
        self.tests = [t for t in db.rows("Tests") if t["Spec no."] == self.product.currentText()]
        for t, first, names in [(self.cg, "Condition", [f"{c['Code']}  {c['Condition']}" for c in self.conds]),
                                (self.tg, "Test", [x["Test"] for x in self.tests])]:
            t.setRowCount(len(names)); t.setColumnCount(len(self.stations) + 1)
            t.setHorizontalHeaderLabels([first] + [str(s) for s in self.stations])
            for r, name in enumerate(names):
                put(t, r, 0, name)
                for c in range(len(self.stations)): put(t, r, c + 1, "", t is self.tg)

    def save(self):
        product = next((p for p in db.rows("Products") if p["Spec no."] == self.product.currentText()), None)
        try:
            start = datetime.strptime(self.start.text(), "%Y-%m-%d %H:%M")
        except ValueError:
            return QMessageBox.warning(self, "Check", "Start must be YYYY-MM-DD HH:MM")
        if not (product and self.stations and self.batch.text().strip() and self.btype.currentText()):
            return QMessageBox.warning(self, "Check", "Product, batch no., batch type and loaded grids are required")
        unit, plan, initial = self.unit.currentText(), [], False
        ticked = lambda t, r, c: t.item(r, c + 1).checkState() == Qt.Checked
        full = sum(float(t["Qty per test"]) for t in self.tests)
        for r, cond in enumerate(self.conds):
            used = False
            for c, s in enumerate(self.stations):
                if not ticked(self.cg, r, c) or (s == 0 and initial): continue
                tests = [t["Test"] for i, t in enumerate(self.tests) if ticked(self.tg, i, c)]
                if not tests:
                    return QMessageBox.warning(self, "Check", f"Tick at least one test for station {s}")
                qty = sum(float(t["Qty per test"]) for t in self.tests if t["Test"] in tests)
                if unit == "Months":
                    y, m = divmod(start.month - 1 + s, 12)
                    y, m = start.year + y, m + 1
                    due = date(y, m, min(start.day, calendar.monthrange(y, m)[1])).isoformat()
                else:
                    due = (start + timedelta(**{unit.lower(): s})).strftime("%Y-%m-%d %H:%M")
                used = True
                if s == 0: initial = True
                plan.append(["Initial" if s == 0 else cond["Code"], f"{s} {unit}", due, 1, qty,
                             self.labels.value(), ", ".join(tests)])
            if used and self.buffer.value():
                n = self.buffer.value()
                plan.append([cond["Code"], "Buffer", "-", n, full * n, self.labels.value() * n, "Reserve"])
        if not plan:
            return QMessageBox.warning(self, "Check", "Tick at least one station")
        db.add("study", {"kind": self.kind.currentText(), "batch": self.batch.text().strip(),
                         "btype": self.btype.currentText(), "start": self.start.text(), "product": product,
                         "tests": self.tests, "conds": [c for c in self.conds if any(p[0] == c["Code"] for p in plan)],
                         "rules": db.rows("Schedule Rules"), "plan": plan})
        self.saved.refresh()
        QMessageBox.information(self, "Saved", f"Packs: {sum(p[3] for p in plan)}\n"
            f"Quantity: {sum(p[4] for p in plan):g} {product['Unit']}\nLabels: {sum(p[5] for p in plan)}")

class Saved(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self); self.list = QComboBox(); lay.addWidget(self.list)
        self.t = grid(["Condition", "Station", "Due", "Packs", "Qty", "Labels", "Tests"]); lay.addWidget(self.t)
        bar = QHBoxLayout(); lay.addLayout(bar)
        for kind in ("Protocol", "Schedule"):
            for ext in ("docx", "pdf"):
                button(bar, f"{kind} ({ext})", lambda _, k=kind, e=ext: self.export(k, e))
        self.list.currentIndexChanged.connect(self.show_plan)
        self.refresh()

    def refresh(self):
        self.studies = db.rows("study"); self.list.clear()
        self.list.addItems([f"{s['product']['Product']} | {s['batch']} | {s['kind']} | {s['start']}" for s in self.studies])
        self.list.setCurrentIndex(len(self.studies) - 1)

    def show_plan(self, i):
        plan = self.studies[i]["plan"] if i >= 0 else []
        self.t.setRowCount(len(plan))
        for r, row in enumerate(plan):
            for c, v in enumerate(row): put(self.t, r, c, v)

    def export(self, kind, ext):
        if self.list.currentIndex() < 0: return
        s = self.studies[self.list.currentIndex()]
        path, _ = QFileDialog.getSaveFileName(self, "Save", f"{kind}_{s['batch']}.{ext}", f"*.{ext}")
        if not path: return
        p = s["product"]
        head = [[k, v] for k, v in p.items()] + [["Batch no.", s["batch"]], ["Batch type", s["btype"]],
                                                 ["Study", s["kind"]], ["Start", s["start"]]]
        plan = [["Condition", "Station", "Due", "Packs", "Qty", "Labels", "Tests"]] + s["plan"]
        sections = [("Study details", head)]
        if kind == "Protocol":
            sections += [("Storage conditions", [["Code", "Name", "Condition"]] +
                          [[c["Code"], c["Name"], c["Condition"]] for c in s["conds"]]),
                         ("Tests and specifications", [["Test", "Specification", "Qty"]] +
                          [[t["Test"], t["Specification"], t["Qty per test"]] for t in s["tests"]]),
                         ("Schedule and sample quantity", plan),
                         ("Approval", [["Role", "Name", "Signature / date"], ["Prepared", "", ""],
                                       ["Reviewed", "", ""], ["Approved", "", ""]])]
        else:
            sections.append(("Schedule", plan))
        try:
            export.write(path, f"{s['kind']} {kind}", sections)
        except OSError as e:
            QMessageBox.warning(self, "Not saved", str(e))

app = QApplication(sys.argv)
app.setWindowIcon(branding.icon())
branding.splash()
saved = Saved(); study = Study(saved)
masters = QTabWidget()
for name in MASTERS: masters.addTab(Master(name), name)
tabs = QTabWidget()
tabs.setTabPosition(QTabWidget.West)
tabs.addTab(masters, "Masters"); tabs.addTab(study, "Studies"); tabs.addTab(saved, "Study plans")
tracking = track.Tracking()
tabs.addTab(tracking, "Schedule & Pulls")
entry, extra = results.Results(), results.Extrapolation()
tabs.addTab(entry, "Results"); tabs.addTab(extra, "Extrapolation")
tabs.currentChanged.connect(lambda _: (study.refresh(), tracking.refresh(), entry.refresh(), extra.refresh()))
study.refresh()
window = branding.with_banner(tabs)
window.setWindowTitle(branding.APP + " - prototype")
window.resize(1200, 800); window.show(); tracking.remind()
sys.exit(app.exec())
