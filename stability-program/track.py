"""Pulls, analysis status, buffer use, reconciliation, labels and reminders."""
import webbrowser
from datetime import datetime, timedelta
from html import escape
from PySide6.QtGui import QColor
from PySide6.QtWidgets import *
import db, export

COLORS = {"Overdue": "#f4b4b4", "Deviated": "#f8cf9c", "On time": "#bfe6bf", "In progress": "#fbeaa0",
          "Due soon": "#bcd8f5", "Scheduled": "#ffffff", "Rule not defined": "#dddddd"}
HEAD = ["Product", "Batch", "Condition", "Station", "Due", "Pulled", "Started", "Completed", "Status", "Deviation / reason"]

def when(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M" if len(text) > 10 else "%Y-%m-%d")

def rule_for(study, cond, station):
    number, found = int(station.split()[0]), None
    for r in study["rules"]:
        try:
            if r["Study type"].lower() != study["kind"].lower(): continue
            if not int(r["From stn"]) <= number <= int(r["To stn"]): continue
        except ValueError:
            continue
        if r["Condition"].lower() == cond.lower(): return r
        if r["Condition"].lower() == "all": found = r
    return found

def status(study, row, t, now):
    r = rule_for(study, row[0], row[1])
    try:
        unit = "hours" if r["Window unit"].lower().startswith("h") else "days"
        win = timedelta(**{unit: float(r["Pull window ±"])})
        start_days = timedelta(days=float(r["Analysis start (days)"]))
        done_days = timedelta(days=float(r["Analysis complete (days)"]))
        soon = timedelta(days=float(r.get("Due soon (days)") or 7))
    except (TypeError, ValueError, KeyError):
        return "Rule not defined"
    due, date_only = when(row[2]), len(row[2]) == 10
    end = due + timedelta(hours=23, minutes=59) if date_only else due
    pulled, started, done = (when(t[k]) if t.get(k) else None for k in ("pulled", "started", "done"))
    if not pulled:
        return "Overdue" if now > end + win else "Due soon" if now >= due - soon else "Scheduled"
    late = not due - win <= pulled <= end + win
    late |= bool(started and started > pulled + start_days) or bool(done and done > pulled + done_days)
    if done:
        return "Deviated" if late else "On time"
    if now > pulled + done_days or (not started and now > pulled + start_days):
        return "Overdue"
    return "Deviated" if late else "In progress"

class Tracking(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        self.summary = QLabel(); lay.addWidget(self.summary)
        self.filter = QComboBox(); self.filter.addItems(["All", "Action needed"] + list(COLORS)); lay.addWidget(self.filter)
        self.filter.currentIndexChanged.connect(lambda _: self.refresh())
        self.t = QTableWidget(0, len(HEAD)); self.t.setHorizontalHeaderLabels(HEAD)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        lay.addWidget(self.t)
        bar = QHBoxLayout(); lay.addLayout(bar)
        actions = [("Mark pulled", lambda: self.record("pulled")), ("Start analysis", lambda: self.record("started")),
                   ("Complete", lambda: self.record("done")), ("Deviation / reason", self.reason),
                   ("Use buffer", self.use_buffer), ("Reconciliation", self.reconcile), ("Print labels", self.labels),
                   ("Export Word", lambda: self.export("docx")), ("Export PDF", lambda: self.export("pdf"))]
        for text, slot in actions:
            b = QPushButton(text); b.clicked.connect(lambda _, s=slot: s()); bar.addWidget(b)
        self.refresh()

    def refresh(self):
        self.studies = db.rows("study")
        self.track = {x["key"]: x for x in db.rows("track")}
        now, counts, self.view, self.out = datetime.now(), {}, [], []
        for i, s in enumerate(self.studies):
            for j, row in enumerate(s["plan"]):
                if row[1] == "Buffer": continue
                key = f"{i}:{j}"; t = self.track.get(key, {})
                st = status(s, row, t, now); counts[st] = counts.get(st, 0) + 1
                wanted = self.filter.currentText()
                if wanted == "Action needed" and st not in ("Overdue", "Due soon", "In progress"): continue
                if wanted not in ("All", "Action needed", st): continue
                self.view.append((i, j, key))
                self.out.append([s["product"]["Product"], s["batch"], row[0], row[1], row[2], t.get("pulled", ""),
                                 t.get("started", ""), t.get("done", ""), st, t.get("reason", "")])
        order = sorted(range(len(self.out)), key=lambda n: self.out[n][4])
        self.out, self.view = [self.out[n] for n in order], [self.view[n] for n in order]
        self.t.setRowCount(len(self.out))
        for r, values in enumerate(self.out):
            for c, v in enumerate(values):
                item = QTableWidgetItem(v); item.setBackground(QColor(COLORS[values[8]])); self.t.setItem(r, c, item)
        self.counts = counts
        done, late = counts.get("On time", 0), counts.get("Deviated", 0)
        rate = f"{100 * done / (done + late):.0f}%" if done + late else "-"
        self.summary.setText("   ".join(f"{k}: {v}" for k, v in counts.items()) + f"   | On time: {rate}")

    def selected(self):
        r = self.t.currentRow()
        if 0 <= r < len(self.view): return self.view[r]
        QMessageBox.information(self, "Select", "Select a schedule row first")

    def store(self, key, **values):
        self.track.setdefault(key, {"key": key}).update(values)
        db.replace("track", list(self.track.values())); self.refresh()

    def record(self, field):
        sel = self.selected()
        if not sel: return
        t = self.track.get(sel[2], {})
        previous = {"started": "pulled", "done": "started"}.get(field)
        if previous and not t.get(previous):
            return QMessageBox.warning(self, "Check", f"Record '{previous}' first")
        if t.get(field):
            return QMessageBox.warning(self, "Check", "Already recorded")
        text, ok = QInputDialog.getText(self, "Date and time", "YYYY-MM-DD HH:MM",
                                        text=datetime.now().strftime("%Y-%m-%d %H:%M"))
        if not ok: return
        try:
            value = datetime.strptime(text, "%Y-%m-%d %H:%M")
            if value > datetime.now() or (previous and value < when(t[previous])): raise ValueError
        except ValueError:
            return QMessageBox.warning(self, "Check", "Invalid, in the future, or before the previous step")
        self.store(sel[2], **{field: text})

    def reason(self):
        sel = self.selected()
        if not sel: return
        text, ok = QInputDialog.getText(self, "Deviation", "Deviation no. and reason",
                                        text=self.track.get(sel[2], {}).get("reason", ""))
        if ok: self.store(sel[2], reason=text)

    def use_buffer(self):
        sel = self.selected()
        if not sel: return
        i, j, _ = sel
        plan = self.studies[i]["plan"]
        cond = plan[j][0]
        for k, row in enumerate(plan):
            if row[0] == cond and row[1] == "Buffer":
                t = self.track.get(f"{i}:{k}", {})
                used = t.get("used", 0)
                if used >= row[3]: break
                why, ok = QInputDialog.getText(self, "Use buffer pack", "Reason")
                if ok and why.strip():
                    self.store(f"{i}:{k}", used=used + 1, reason="; ".join(filter(None, [t.get("reason"), why])))
                return
        QMessageBox.warning(self, "Buffer", "No buffer pack available for this condition")

    def reconcile(self):
        sel = self.selected()
        if not sel: return
        i = sel[0]
        charged = pulled = used = 0
        for j, row in enumerate(self.studies[i]["plan"]):
            if row[0] == "Initial": continue
            t = self.track.get(f"{i}:{j}", {})
            charged += row[3]; used += t.get("used", 0); pulled += bool(t.get("pulled"))
        QMessageBox.information(self, "Reconciliation", f"Charged: {charged}\nWithdrawn: {pulled}\n"
                                f"Buffer used: {used}\nBalance: {charged - pulled - used}")

    def labels(self):
        sel = self.selected()
        if not sel: return
        s = self.studies[sel[0]]; p = s["product"]; cards = []
        for cond, stn, due, packs, qty, n, tests in s["plan"]:
            for k in range(packs):
                lines = [f"{s['kind'].upper()} SAMPLE - {p.get('Material type (API/Intermediate)', '')}",
                         f"{p['Product']} {p.get('Stage', '')}", f"Batch: {s['batch']} ({s['btype']})",
                         f"Spec: {p['Spec no.']}", f"Condition: {cond}  Station: {stn}  Pack {k + 1}/{packs}",
                         f"Due: {due}   Qty: {qty / packs:g} {p['Unit']}", "Charged by/date: ________"]
                cards += ["<div>" + "<br>".join(map(escape, lines)) + "</div>"] * (n // packs)
        out = db.BASE / "labels.html"
        out.write_text("<meta charset='utf-8'><style>body{display:flex;flex-wrap:wrap;gap:3mm;font:9pt Arial}"
                       "div{width:90mm;border:1px solid;padding:2mm;break-inside:avoid}</style>" + "".join(cards),
                       encoding="utf-8")
        webbrowser.open(out.as_uri())

    def export(self, ext):
        path, _ = QFileDialog.getSaveFileName(self, "Save", f"Schedule_status.{ext}", f"*.{ext}")
        if not path: return
        try:
            export.write(path, "Stability and hold time schedule", [("Schedule status", [HEAD] + self.out)])
        except OSError as e:
            QMessageBox.warning(self, "Not saved", str(e))

    def remind(self):
        n, m = self.counts.get("Overdue", 0), self.counts.get("Due soon", 0)
        if n or m:
            QMessageBox.warning(self, "Reminder", f"Overdue: {n}\nDue soon: {m}")
