"""Generate matching transparent, repository-hosted GitHub statistics cards."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring


def render_stats(data: dict, theme: str, languages: bool = False) -> str:
    dark = theme == "dark"
    title = "#79A8FF" if dark else "#275DAD"
    ink = "#57D9D0" if dark else "#087E8B"
    purple = "#C792EA" if dark else "#9B4DCA"
    muted = "#9CA3AF" if dark else "#475569"
    border = "#30363D" if dark else "#D0D7DE"
    root = Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 440 210",
                   width="440", height="210", role="img")
    SubElement(root, "title").text = "Top languages" if languages else "GitHub statistics"
    SubElement(root, "rect", x="1", y="1", width="438", height="208", rx="5",
               fill="none", stroke=border)

    def label(x, y, value, color=ink, size=14, anchor="middle", weight="400"):
        SubElement(root, "text", x=str(x), y=str(y), fill=color,
                   **{"font-family": "Verdana, sans-serif", "font-size": str(size),
                      "text-anchor": anchor, "font-weight": weight}).text = str(value)

    def divider(x1, y1, x2, y2):
        SubElement(root, "line", x1=str(x1), y1=str(y1), x2=str(x2), y2=str(y2),
                   stroke=border)

    label(220, 31, "Most Used Languages" if languages else "GitHub Statistics", title, 18, weight="600")
    divider(18, 45, 422, 45)
    if languages:
        counts = [(str(k), v) for k, v in data.get("languages", {}).items()
                  if type(v) is int and v > 0]
        counts.sort(key=lambda pair: pair[1], reverse=True)
        total = sum(v for _, v in counts)
        palette = ["#79A8FF", "#57D9D0", "#C792EA", "#F59E72", "#EAB308", "#64748B"]
        if total:
            SubElement(root, "rect", x="20", y="61", width="400", height="10",
                       rx="3", fill=border)
            x = 20.0
            for i, (name, value) in enumerate(counts[:6]):
                width = 400 * value / total
                SubElement(root, "rect", x=str(x), y="61", width=str(width), height="10",
                           fill=palette[i])
                x += width
                col, row = i % 2, i // 2
                left, y = 20 + col * 204, 98 + row * 25
                SubElement(root, "circle", cx=str(left + 3), cy=str(y - 4), r="3",
                           fill=palette[i])
                # Limit long labels to fit each column, preserving the percentage.
                name = name if len(name) <= 18 else name[:17] + "…"
                label(left + 12, y, f"{name} {value / total:.1%}", palette[i],
                      11 if len(name) < 15 else 10, anchor="start")
            remaining = total - sum(v for _, v in counts[:6])
            if remaining:
                label(220, 169, f"Other languages: {remaining / total:.1%}", muted, 10)
        else:
            label(220, 115, "Language data unavailable", muted)
        divider(18, 179, 422, 179)
        label(220, 196, "Public non-fork repository code bytes", muted, 10)
    else:
        stats = data.get("github_stats") or {}
        divider(220, 64, 220, 159)
        for x, value, name, color in (
            (110, stats.get("total_stars", "—"), "Total Stars", title),
            (330, stats.get("public_repos", "—"), "Public Repositories", purple),
        ):
            number = f"{value:,}" if type(value) is int else value
            label(x, 111, number, color, 33 if len(str(number)) <= 5 else 24, weight="700")
            label(x, 140, name, ink, 14, weight="600")
        divider(18, 179, 422, 179)
        label(220, 196, "Public non-fork repositories only", muted, 10)
    return tostring(root, encoding="unicode")


def write_stats_svgs(data: dict, output_dir: Path) -> None:
    for theme in ("dark", "light"):
        for kind in ("overview", "languages"):
            path = output_dir / f"stats-{kind}-{theme}.svg"
            path.write_text(render_stats(data, theme, kind == "languages"), encoding="utf-8")
