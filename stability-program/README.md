# Stability & Hold Time Manager (prototype, not GMP validated)

    pip install -r requirements.txt
    python main.py

Windows exe: `pip install pyinstaller && pyinstaller --noconsole --collect-data docx main.py`

Order of use: Masters (Products, Tests, Conditions, Batch Types; click Save on each) > Studies > Schedule.
The `Spec no.` links tests to a product.

## API plants and intermediates
In Masters > Products, set Material type (API or Intermediate) and Stage (e.g. wet cake, dried intermediate).
Intermediate hold time: choose study type `Hold time`, unit `Hours` or `Days`, and type your own stations.
Define Schedule Rules (Study type `Stability` or `Hold time`) BEFORE saving a study; each study keeps a copy.

## Status
- Done: masters, study planning, Word/PDF export, pulls, status colours, buffer use, reconciliation, labels, start-up reminder.
- Done: results entry, trend charts, retest period proposal (ICH Q1E decision tree logic), Word/PDF summary.
- Verify the decision logic against ICH Q1 (2026) Annex 2 Figure 4 and hand-check regression before any real use.
