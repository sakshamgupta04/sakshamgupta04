"""Generate transparent, repository-hosted GitHub statistics cards."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring


def render_stats(data: dict, theme: str, languages: bool = False) -> str:
    dark = theme == "dark"
    title = "#79A8FF" if dark else "#275DAD"
    ink = "#57D9D0" if dark else "#087E8B"
    muted = "#9CA3AF" if dark else "#475569"
    root = Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 440 210",
                   width="440", height="210", role="img")
    SubElement(root, "title").text = "Top languages" if languages else "GitHub statistics"

    def label(x, y, value, color=ink, size=14):
        SubElement(root, "text", x=str(x), y=str(y), fill=color,
                   **{"font-family": "Verdana, sans-serif", "font-size": str(size)}).text = str(value)

    label(20, 30, "Most used languages" if languages else "GitHub statistics", title, 19)
    if languages:
        counts = [(str(k), v) for k, v in data.get("languages", {}).items()
                  if isinstance(v, int) and v > 0]
        counts.sort(key=lambda pair: pair[1], reverse=True)
        total = sum(v for _, v in counts)
        palette = ["#79A8FF", "#57D9D0", "#C792EA", "#F59E72", "#EAB308", "#64748B"]
        x = 20.0
        for i, (name, value) in enumerate(counts[:6]):
            width = 400 * value / total
            SubElement(root, "rect", x=str(x), y="48", width=str(width), height="9",
                       fill=palette[i])
            x += width
            col, row = i % 2, i // 2
            label(20 + col * 210, 83 + row * 30, f"● {name[:18]} {value / total:.1%}", palette[i], 12)
        if not total:
            label(20, 90, "Language data unavailable", muted)
        label(20, 190, "Public non-fork repository code bytes", muted, 11)
    else:
        stats = data.get("github_stats") or {}
        label(20, 80, "★  Total stars", ink, 16)
        label(320, 80, stats.get("total_stars", "—"), title, 19)
        label(20, 125, "▣  Public repositories", ink, 16)
        label(320, 125, stats.get("public_repos", "—"), title, 19)
        label(20, 190, "Public non-fork repositories only", muted, 11)
    return tostring(root, encoding="unicode")


def write_stats_svgs(data: dict, output_dir: Path) -> None:
    for theme in ("dark", "light"):
        for kind in ("overview", "languages"):
            path = output_dir / f"stats-{kind}-{theme}.svg"
            path.write_text(render_stats(data, theme, kind == "languages"), encoding="utf-8")
