"""Presentation-only correction: incomplete pilot has EEG curves, no fitted predictions.

The original sealed report retains its generic prediction title. This standalone
figure uses the same frozen measurements and does not change scientific results.
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
result = json.loads((ROOT / "results.json").read_text())
assert result["status"] == "descriptive_incomplete_people_or_conditions"
assert result["levels"] == {}
people = [json.loads((ROOT / f"{p}_EEG.json").read_text()) for p in result["EEG_people_analyzed"]]
fig, axes = plt.subplots(len(people), 2, figsize=(11, 3.5 * len(people)), squeeze=False, constrained_layout=True)
for i, person in enumerate(people):
    for j, rate in enumerate((35., 40.)):
        ax = axes[i, j]
        for variant, style, label in (("primary", "o-", "Po kontroli jakości"), ("technical_only", "x--", "Tylko kontrola techniczna")):
            rows = sorted([r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == variant and r["rate_hz"] == rate], key=lambda r: r["depth"])
            assert all(r["complete"] for r in rows)
            ax.plot([r["depth"] * 100 for r in rows], [r["measurement"]["target_log_power"] for r in rows], style, label=label, linewidth=2)
        ax.set_xscale("log", base=2)
        ax.set_xticks([6.25, 12.5, 25, 50, 100], labels=["6.25", "12.5", "25", "50", "100"])
        ax.set_title(f"{person['participant']} · {rate:g} Hz")
        ax.set_xlabel("Głębokość modulacji [%]")
        ax.set_ylabel("Moc odpowiedzi [dB, jednostki źródła]")
        ax.grid(alpha=.2)
axes[0, 0].legend(fontsize=8)
fig.suptitle("KV2TM · pomiary EEG dwóch osób\nAnaliza opisowa: bez porównania modeli na ludziach")
for extension in ("png", "svg"):
    fig.savefig(ROOT / f"EEG_descriptive.{extension}", dpi=150)
plt.close(fig)
