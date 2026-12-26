"""Create printable figures from the saved measurements. Requires matplotlib."""
import csv
from pathlib import Path
from statistics import median
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

root = Path(sys.argv[1])
out = root / "graphs"
out.mkdir(exist_ok=True)
names = ["baseline", "symmetric", "jitter", "loss", "asymmetric"]
labels = ["Baseline", "Symmetric", "Jitter", "Loss", "Asymmetric"]
colors = ["#32548b", "#137c79", "#d56320", "#8856a7", "#b43951"]
ink = "#192c43"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bfccd5", "text.color": ink, "axes.labelcolor": ink,
                     "xtick.color": ink, "ytick.color": ink, "axes.titleweight": "bold",
                     "axes.titlelocation": "left", "axes.titlepad": 12})


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


runs = read(root / "runs.csv")
seeds = sorted({r["seed"] for r in runs})
groups = [[r for r in runs if r["scenario"] == n] for n in names]


def page(title, subtitle):
    fig, axes = plt.subplots(2, 1, figsize=(11, 8))
    fig.subplots_adjust(top=.735, bottom=.10, left=.10, right=.96, hspace=.66)
    fig.text(.10, .94, "CDDAP    /    EXPERIMENTAL RESULTS", color="#137c79", weight="bold", size=10)
    fig.text(.10, .88, title, weight="bold", size=20)
    fig.text(.10, .83, subtitle, size=11)
    for ax in axes:
        ax.grid(axis="y", color="#dce4ec", linewidth=.7)
        ax.set_axisbelow(True)
    return fig, axes


def save(name):
    fig.savefig(out / (name + ".png"), dpi=155)
    pdf.savefig(fig)
    plt.close(fig)


def range_plot(ax, key, title, units):
    for i, group in enumerate(groups):
        values = [float(r[key]) for r in group]
        ax.vlines(i, min(values), max(values), color=colors[i], lw=2)
        ax.scatter([i]*len(values), values, facecolor="white", edgecolor=colors[i], s=38)
        ax.scatter(i, median(values), marker="D", color=colors[i], zorder=3, s=60)
        ax.annotate(f"{median(values):.2f}", (i, median(values)), xytext=(13, 0),
                    textcoords="offset points", va="center", color=colors[i], weight="bold")
    ax.set_xticks(range(5), labels)
    ax.set(xlim=(-.45,4.56), ylabel=units, title=title)


with PdfPages(out / "CDDAP-results.pdf") as pdf:
    fig, (top, bottom) = page("Target accuracy and coordination",
        f"{len(seeds)} repetitions per scenario. Each circle is a run. Diamonds show medians and lines show ranges.")
    range_plot(top, "worst_error_ms", "Largest absolute error relative to the target", "Error (ms)")
    top.axhline(15, ls="--", color=ink, lw=1)
    top.text(-.4, 15.5, "General 15 ms limit", size=9)
    range_plot(bottom, "max_spread_ms", "Largest time gap between two clients executing one command", "Spread (ms)")
    save("01-timing")

    fig, (top, bottom) = page("Execution divergence versus network jitter",
        "Each dot represents one run. RTT variation is measured before any forced late arrivals.")
    for i, group in enumerate(groups):
        top.scatter([float(r["rtt_variance_ms2"])**.5 for r in group],
                    [float(r["max_spread_ms"]) for r in group], s=56, color=colors[i],
                    alpha=.85, label=labels[i])
    top.set(xscale="log", xlabel="RTT standard deviation (ms, log scale)", ylabel="Maximum spread (ms)")
    top.legend(ncol=3, loc="upper left", frameon=False, fontsize=9)
    range_plot(bottom, "mean_variance_ms2", "Mean execution variance across the 50 commands", "Variance (ms²)")
    save("02-divergence")

    fig, (top, bottom) = page("Clock offset and synchronization drift",
        f"Client 1, seed {seeds[0]}. All processes share a host clock. Changes reflect estimation error and path delay.")
    for i, name in enumerate(names):
        folder = root / name / seeds[0]
        cutoff = int(read(folder / "commands.csv")[49]["target_ms"])
        data = [r for r in read(folder / "sync.csv") if r["client"]=="1" and int(r["t4"])<=cutoff]
        x = [(int(r["t4"])-int(data[0]["t4"]))/1000 for r in data]
        if name == "jitter":
            top.plot(x, [float(r["raw_ms"]) for r in data], color="#99afc0", label="Raw sample")
            top.plot(x, [int(r["offset_ms"]) for r in data], color=colors[i], lw=2, label="Rolling mean")
        bottom.plot(x, [int(r["offset_ms"]) for r in data], lw=1.8, color=colors[i], label=labels[i])
    top.set(title="Eight-sample averaging under jitter", ylabel="Offset (ms)")
    top.legend(loc="upper right", ncol=2, frameon=True, fontsize=9)
    bottom.set(title="Filtered offset over time", ylabel="Offset (ms)", xlabel="Elapsed time (s)")
    bottom.legend(ncol=5, loc="center", frameon=False, fontsize=9)
    save("03-synchronization")

    fig, (top, bottom) = page("Timing across the command sequence",
        "Each point shows the median across repetitions for that command. Signed error is positive for late execution.")
    for i, name in enumerate(names):
        data = [read(root/name/s/"commands.csv")[:50] for s in seeds]
        for ax, key in [(top, "mean_error_ms"), (bottom, "divergence_ms")]:
            y = [median(float(row[key]) for row in rows if row[key]) for rows in zip(*data)]
            ax.plot(range(1,51), y, color=colors[i], label=labels[i], lw=1.7)
            ax.set_xlim(1,50)
    top.set(title="Mean signed execution error", ylabel="Error (ms)")
    top.legend(loc="center", ncol=5, fontsize=9, frameon=False)
    bottom.set(title="Latest minus earliest execution", ylabel="Spread (ms)", xlabel="Command number")
    save("04-command-trends")

    fig, (top, bottom) = page("Loss, confirmation and deadline rejection",
        "Each run sends 2,500 regular actions and 250 additional probes with a delay longer than their lead time.")
    for ax, keys, title, units in [
        (top, ["executed","confirmed"], "Regular actions", "Share of 2,500 (%)"),
        (bottom, ["probe_received","deadline_misses"], "Delayed probes", "Share of 250 (%)")]:
        for j,key in enumerate(keys):
            values = [float(r[key])*100/(2500 if ax is top else 250) for r in groups[3]]
            bars = ax.bar([i+.34*j-.17 for i in range(len(seeds))], values, width=.33,
                          color=[colors[0],colors[1]][j], label=key.replace("_"," ").capitalize())
            ax.bar_label(bars, fmt="%.2f%%", size=9, padding=2)
        ax.set_xticks(range(len(seeds)), seeds)
        ax.set(ylim=(0,120), title=title, ylabel=units)
        ax.legend(loc="lower center", ncol=2, framealpha=1, fontsize=9)
    bottom.set_xlabel("Seed")
    save("05-loss")

    fig, (top, bottom) = page("Round-trip delay and variation",
        "All client samples through the last regular deadline. The variance uses the population formula.")
    range_plot(top, "mean_rtt_ms", "Mean round-trip time", "RTT (ms)")
    range_plot(bottom, "rtt_variance_ms2", "RTT variance", "Variance (ms², log scale)")
    bottom.set_yscale("log")
    save("06-rtt")
