"""Generate the platform's self-contained SVG architecture diagrams."""

from html import escape
from pathlib import Path


OUT = Path(__file__).parent
INK = "#17324D"
MUTED = "#5D7185"
COLORS = {
    "blue": ("#1769C2", "#E8F3FF"),
    "violet": ("#7951C8", "#F1EBFF"),
    "teal": ("#087F86", "#E5F7F4"),
    "orange": ("#C76825", "#FFF1E6"),
    "green": ("#27864D", "#E9F7ED"),
    "pink": ("#B34978", "#FCEBF3"),
}

# Original, simple stroke icons. Paths use a 24 × 24 coordinate system.
ICONS = {
    "book": '<path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1v15"/>',
    "screen": '<rect x="3" y="4" width="18" height="14" rx="2"/><path d="M8 21h8M12 18v3M6 8h12M6 12h7"/>',
    "server": '<rect x="3" y="3" width="18" height="8" rx="2"/><rect x="3" y="13" width="18" height="8" rx="2"/><path d="M7 7h.01M7 17h.01M11 7h7M11 17h7"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 2 4 3 9 3s9-1 9-3V5M3 12c0 2 4 3 9 3s9-1 9-3"/>',
    "cloud": '<path d="M7 19h12a4 4 0 0 0 0-8h-.6A6 6 0 0 0 7 9a5 5 0 0 0 0 10Z"/><path d="M12 12v6m-3-3 3 3 3-3"/>',
    "brain": '<path d="M12 5a4 4 0 0 0-7 2 4 4 0 0 0-1 6 4 4 0 0 0 3 6c2 2 5 0 5-2V5Zm0 0a4 4 0 0 1 7 2 4 4 0 0 1 1 6 4 4 0 0 1-3 6c-2 2-5 0-5-2V5Z"/><path d="M8 10c2 0 3 1 4 3m4-3c-2 0-3 1-4 3"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v6l4 2"/>',
    "key": '<circle cx="8" cy="9" r="5"/><path d="m11.5 12.5 9 9m-4-4 2-2m-4 0 2-2"/>',
    "layers": '<path d="m12 3 10 6-10 6L2 9l10-6Zm-10 11 10 6 10-6M2 18l10 5 10-5"/>',
    "page": '<path d="M5 2h10l5 5v15H5V2Zm10 0v5h5M8 12h9M8 16h9"/>',
    "chart": '<path d="M3 21h18M6 18V9h3v9m3 0V4h3v14m3 0v-6h3v6"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-5 4-5 14 0 18m0-18c5 4 5 14 0 18"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m7 12 3 3 7-7"/>',
    "pen": '<path d="m4 17 11-11 3 3L7 20l-4 1 1-4Zm9-9 3 3M17 4l3 3"/>',
    "filter": '<path d="M3 5h18l-7 8v6l-4 2v-8L3 5Z"/>',
    "coins": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v5c0 2 4 3 8 3s8-1 8-3V6M4 11v5c0 2 4 3 8 3s8-1 8-3v-5M4 16v3c0 2 4 3 8 3s8-1 8-3v-3"/>',
    "lock": '<rect x="4" y="11" width="16" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4m-5 4v3"/>',
    "scan": '<path d="M8 3H4v4m12-4h4v4M4 17v4h4m12-4v4h-4M4 12h16M7 8h10m-10 8h10"/>',
    "people": '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2H3Zm14-15a3 3 0 0 1 0 6m1 3a5 5 0 0 1 3 5v1h-4"/>',
}


def icon(name, x, y, size, color="white"):
    return (f'<g transform="translate({x} {y}) scale({size / 24})" fill="none" '
            f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{ICONS[name]}</g>')


def text(x, y, value, size=19, weight=400, color=INK, anchor="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" '
            f'font-family="Inter, Segoe UI, Arial, sans-serif" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{escape(value)}</text>')


def line(x1, y1, x2, y2, color="#8FA9C0", width=3, arrow=True, dashed=False):
    marker = ' marker-end="url(#arrow)"' if arrow else ""
    dash = ' stroke-dasharray="8 7"' if dashed else ""
    return (f'<path d="M{x1} {y1} L{x2} {y2}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{marker}{dash}/>')


def path(d, color="#8FA9C0", width=3, arrow=True, dashed=False):
    marker = ' marker-end="url(#arrow)"' if arrow else ""
    dash = ' stroke-dasharray="8 7"' if dashed else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round"{marker}{dash}/>')


def card(x, y, w, h, title, lines, icon_name, color="blue", tag=None):
    accent, tint = COLORS[color]
    o = [f'<g filter="url(#shadow)"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="19" fill="white" stroke="#DDE7EF"/></g>',
         f'<rect x="{x}" y="{y}" width="{w}" height="7" rx="3" fill="{accent}"/>',
         f'<circle cx="{x + 39}" cy="{y + 43}" r="23" fill="{accent}"/>',
         icon(icon_name, x + 26, y + 30, 26),
         text(x + 74, y + 44, title, 19 if w < 400 and tag else 22, 700)]
    if tag:
        o += [f'<rect x="{x + w - 106}" y="{y + 26}" width="90" height="27" rx="13" fill="{tint}"/>',
              text(x + w - 61, y + 45, tag, 12, 700, accent, "middle")]
    for i, part in enumerate(lines):
        o.append(text(x + 24, y + 84 + i * 24, part, 16, 400, MUTED))
    return "".join(o)


def shell(title, subtitle, width, height):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(subtitle)}</desc>',
            '<defs><filter id="shadow" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="5" stdDeviation="8" flood-color="#17324D" flood-opacity="0.08"/></filter>',
            '<marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="#8FA9C0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>',
            f'<rect width="{width}" height="{height}" fill="#F7FAFD"/>',
            '<rect x="0" y="0" width="14" height="130" fill="#1769C2"/>',
            text(55, 69, title, 38, 800), text(55, 104, subtitle, 19, 400, MUTED)]


def save(name, elements):
    (OUT / name).write_text("\n".join(elements + ["</svg>"]) + "\n", encoding="utf-8")


def architecture():
    s = shell("Platform architecture", "User-controlled AI book translation, benchmarking and review", 1600, 1080)
    # Connectors sit beneath the cards.
    s += [line(800, 264, 800, 321),
          path("M800 472 V509 H215 V535", arrow=True),
          path("M800 472 V509 H605 V535", arrow=True),
          path("M800 472 V509 H995 V535", arrow=True),
          path("M800 472 V509 H1385 V535", arrow=True),
          line(800, 472, 800, 748),
          line(800, 858, 800, 896)]
    s += [card(500, 156, 600, 108, "Web studio", ["Benchmark • page viewer • review decisions"], "screen", "blue", "NEXT.JS"),
          card(500, 322, 600, 150, "Application API", ["Books, versions, budgets and access control", "FastAPI / Python domain services"], "server", "teal", "FASTAPI"),
          card(50, 536, 330, 154, "Durable jobs", ["Batch lifecycle and recovery", "Manual submission signals"], "clock", "orange", "TEMPORAL"),
          card(440, 536, 330, 154, "LLM Gateway", ["Pure HTTPS batch APIs", "Archived requests & responses"], "brain", "violet", "STDLIB HTTP"),
          card(830, 536, 330, 154, "System records", ["Versions, findings and costs", "Relational constraints + JSONB"], "database", "green", "POSTGRES"),
          card(1220, 536, 330, 154, "Artifact storage", ["PDFs in object storage", "LLM I/O on block volume"], "cloud", "pink", "ARCHIVE"),
          card(500, 748, 600, 110, "LLM gateway + adapters", ["Archive I/O • batch APIs • usage normalization"], "layers", "blue"),
          card(205, 898, 350, 125, "Anthropic", ["Claude models and batches"], "cloud", "orange"),
          card(625, 898, 350, 125, "Google Gemini", ["Gemini Developer API / Vertex"], "globe", "violet"),
          card(1045, 898, 350, 125, "OpenAI", ["Models and batch endpoints"], "brain", "green")]
    s += [path("M800 858 V879 H380 V894", arrow=True),
          line(800, 858, 800, 894),
          path("M800 858 V879 H1220 V894", arrow=True)]
    save("system-architecture.svg", s)


def lifecycle():
    s = shell("Book lifecycle", "Explicit approval gates from sample selection through edition export", 1600, 900)
    xs = [43, 433, 823, 1213]
    top, bottom = 190, 500
    for i in range(3):
        s.append(line(xs[i] + 344, top + 105, xs[i + 1] - 7, top + 105))
    s.append(path(f"M{xs[3] + 172} {top + 210} V{bottom - 20}", arrow=True))
    for i in (3, 2, 1):
        s.append(line(xs[i] - 7, bottom + 105, xs[i - 1] + 350, bottom + 105))
    steps = [
        (xs[0], top, "1  Prepare book", ["Upload source and inspect scans", "Select languages and page types"], "book", "blue"),
        (xs[1], top, "2  Benchmark", ["Pick candidate pages and models", "Run prompts and independent judges"], "chart", "violet"),
        (xs[2], top, "3  Choose strategy", ["Compare quality, coverage and cost", "Freeze prompt and workflow versions"], "filter", "teal"),
        (xs[3], top, "4  Plan batch", ["Choose stage, pages and request size", "Preview exact scope and spend"], "page", "orange"),
        (xs[3], bottom, "5  Submit batches", ["Run one, selected or all planned", "Track pending and incurred cost"], "cloud", "orange"),
        (xs[2], bottom, "6  Validate", ["Keep successful page outputs", "Inspect failures and retry manually"], "check", "green"),
        (xs[1], bottom, "7  Review batches", ["Plan from validated translations", "Run selected reviews; resolve findings"], "pen", "pink"),
        (xs[0], bottom, "8  Export", ["Select approved content version", "Publish HTML, JSON or other formats"], "layers", "blue"),
    ]
    for x, y, title, detail, symbol, color in steps:
        s.append(card(x, y, 344, 210, title, detail, symbol, color))
    s += [text(800, 842, "Every paid stage and retry is a separate, reviewable action by default.", 18, 600, INK, "middle")]
    save("book-lifecycle.svg", s)


def review():
    s = shell("Review and correction", "Evidence stays visible; a decision does not edit the book until Apply", 1600, 980)
    s += [path("M536 442 H585", arrow=True), path("M1000 442 H1055", arrow=True),
          path("M1305 684 V737", arrow=True)]
    s += [card(55, 180, 480, 505, "Read the reviewed page", [], "scan", "blue"),
          card(590, 180, 410, 505, "Decide each finding", [], "pen", "violet"),
          card(1055, 180, 490, 505, "Preview and apply", [], "check", "green"),
          card(1055, 741, 490, 167, "Version and impact", ["New immutable text version", "Flag affected relay translations"], "layers", "orange")]
    # Miniatures inside the three principal panels.
    s += ['<rect x="81" y="279" width="138" height="195" rx="8" fill="#E8F3FF" stroke="#B8D3EB"/>',
          icon("book", 130, 342, 36, "#1769C2"),
          text(150, 410, "SOURCE", 13, 700, "#1769C2", "middle"),
          '<rect x="233" y="279" width="275" height="195" rx="8" fill="#F7FAFD" stroke="#DCE6EE"/>',
          text(249, 308, "ALIGNED TEXT", 13, 700, MUTED),
          '<path d="M249 331h238M249 353h216M249 375h232M249 397h187M249 419h225M249 441h198" stroke="#AFC0CF" stroke-width="5" stroke-linecap="round"/>',
          '<rect x="81" y="496" width="427" height="149" rx="10" fill="#FFF1E6"/>',
          text(99, 526, "REVIEWER FINDING", 14, 800, "#C76825"),
          text(99, 556, "Evidence • suggestion • explanation", 17, 600),
          text(99, 585, "Localized meaning impact and third opinion", 16, 400, MUTED),
          text(99, 621, "Glossary  ·  notes  ·  ambiguities", 15, 500, MUTED)]
    for y, label, color in [(300, "Accept suggestion", "green"), (380, "Reject suggestion", "pink"), (460, "Amend wording", "violet")]:
        accent, tint = COLORS[color]
        s += [f'<rect x="616" y="{y}" width="358" height="59" rx="12" fill="{tint}" stroke="{accent}" stroke-opacity=".25"/>',
              f'<circle cx="648" cy="{y + 30}" r="16" fill="{accent}"/>',
              icon("check" if label.startswith("Accept") else "pen" if label.startswith("Amend") else "filter", 638, y + 20, 20),
              text(680, y + 38, label, 18, 700)]
    s += [text(616, 568, "Record rationale and actor for each choice", 16, 400, MUTED),
          text(616, 600, "Unresolved findings stay unchanged", 16, 400, MUTED),
          text(1081, 304, "1  Select ready findings", 18, 700),
          text(1081, 344, "2  Compare before / after text", 18, 700),
          text(1081, 384, "3  Check anchors and conflicts", 18, 700),
          text(1081, 424, "4  Apply one or many by page", 18, 700),
          '<rect x="1081" y="482" width="438" height="124" rx="11" fill="#E9F7ED"/>',
          text(1101, 515, "BATCH RESULT", 14, 800, "#27864D"),
          text(1101, 548, "Applied  ·  skipped  ·  blocked", 17, 600),
          text(1101, 580, "No partial edits within a page", 16, 400, MUTED),
          text(55, 912, "Original output, reviewer suggestion, user amendment and applied version remain available.", 18, 600)]
    save("review-correction.svg", s)


def cost_flow():
    s = shell("Usage and cost flow", "Benchmark measurements forecast the book; provider results grow the incurred-cost ledger", 1600, 875)
    xs = [43, 433, 823, 1213]
    top, bottom = 185, 500
    for i in range(3):
        s.append(line(xs[i] + 344, top + 100, xs[i + 1] - 7, top + 100))
        s.append(line(xs[i] + 344, bottom + 100, xs[i + 1] - 7, bottom + 100))
    s += [card(xs[0], top, 344, 200, "Benchmark batches", ["Measured input and output usage", "Candidate + judge attempts"], "chart", "violet"),
          card(xs[1], top, 344, 200, "Per-page profile", ["Model, language, task and page type", "Request overhead kept separate"], "page", "blue"),
          card(xs[2], top, 344, 200, "Full-book forecast", ["Remaining pages × batch prices", "Success cost + failure allowance"], "coins", "orange"),
          card(xs[3], top, 344, 200, "Approved plan", ["Frozen batch IDs and spend ceiling", "One, selected or all planned"], "check", "green"),
          card(xs[0], bottom, 344, 200, "Provider results", ["Raw responses and reported usage", "Failures and retries included"], "cloud", "violet"),
          card(xs[1], bottom, 344, 200, "Cost ledger", ["One idempotent entry per attempt", "Price snapshot and provenance"], "database", "teal"),
          card(xs[2], bottom, 344, 200, "Live UI totals", ["Batch, book and portfolio cost", "Pending amount stays estimated"], "screen", "blue"),
          card(xs[3], bottom, 344, 200, "Budget guard", ["Reserve in-flight spend", "Stop launching at approved limit"], "lock", "pink")]
    s += [path("M1385 385 V480", arrow=True),
          text(800, 806, "Actual cost updates when a provider releases usage; all request and response artifacts remain auditable.", 18, 600, INK, "middle")]
    save("usage-and-cost.svg", s)


if __name__ == "__main__":
    architecture()
    lifecycle()
    review()
    cost_flow()
    print("Generated system-architecture.svg, book-lifecycle.svg, review-correction.svg, usage-and-cost.svg")
