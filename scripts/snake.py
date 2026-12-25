"""Draw the snake that eats a year of contributions and leaves a phrase behind.

Usage: GITHUB_TOKEN=... python scripts/snake.py <login> <out_dir> <phrase>
"""
import json
import os
import sys
import urllib.request
from collections import deque

ROWS, STEP, DOT, PAD = 7, 16, 5, 8
EDGE = STEP + DOT + 1  # room for the snake to pass above and below the grid
BODY = 7
GLYPHS = {
    "S": "### #.. ### ..# ###", "T": "### .#. .#. .#. .#.", "I": "# # # # #",
    "L": "#.. #.. #.. #.. ###", "E": "### #.. ##. #.. ###", "A": "### #.# ### #.# #.#",
    "R": "### #.# ##. #.# #.#", "N": "#...# ##..# #.#.# #..## #...#", "G": "### #.. #.# #.# ###", "K": "#..# #.#. ##.. #.#. #..#",
    "Y": "#.# #.# .#. .#. .#.", "H": "#.# #.# ### #.# #.#", "O": "### #.# #.# #.# ###",
}
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
THEMES = {
    "dark": (["#171c23", "#0e4429", "#006d32", "#26a641", "#39d353"], "#f0f6fc", "#39d353"),
    "light": (["#f1f3f5", "#9be9a8", "#40c463", "#30a14e", "#216e39"], "#1f2328", "#30a14e"),
}

def fetch(login):
    query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
      weeks{contributionDays{contributionLevel weekday}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": {"login": login}}).encode(),
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if data.get("errors"):
        sys.exit(f"GitHub API error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {(c, d["weekday"]): LEVELS.index(d["contributionLevel"])
            for c, w in enumerate(weeks) for d in w["contributionDays"]}, len(weeks)

def phrase(text, cols):
    cells, x = set(), 0
    for ch in text:
        if ch == " ":
            x += 2
            continue
        rows = GLYPHS[ch].split()
        cells |= {(x + i, y + 1) for y, row in enumerate(rows) for i, c in enumerate(row) if c == "#"}
        x += len(rows[0]) + 1
    left = (cols - (x - 1)) // 2
    if left < 0:
        sys.exit("The phrase is wider than the graph")
    return {(cx + left, cy) for cx, cy in cells}

def route(targets, cols):
    """Walk to the nearest target, favouring the left, never through the snake's own body."""
    path, left = [(-1, 3)], set(targets)
    while left:
        edge = min(x for x, _ in left)
        body = set(path[-BODY:])
        seen, queue, best = {path[-1]: None}, deque([(path[-1], 0)]), None
        while queue:
            cell, dist = queue.popleft()
            if best and dist > best[0]:
                break
            if cell in left:
                score = dist + 1.5 * (cell[0] - edge)
                if not best or score < best[0]:
                    best = (score, cell)
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                n = (cell[0] + dx, cell[1] + dy)
                if n not in seen and n not in body and -2 <= n[0] <= cols and -1 <= n[1] <= ROWS:
                    seen[n] = cell
                    queue.append((n, dist + 1))
        if not best:
            sys.exit("The snake trapped itself")
        leg, cell = [], best[1]
        while cell != path[-1]:
            leg.append(cell)
            cell = seen[cell]
        path += reversed(leg)
        left -= set(path)
    while path[-1][0] < cols + BODY + 1:
        path.append((path[-1][0] + 1, path[-1][1]))
    return path

def dots(cells):
    """Round-capped points, grouped so every colour and size is a single element."""
    groups = {}
    for (x, y), style in cells.items():
        groups.setdefault(style, []).append(f"M{x * STEP} {y * STEP}h0")
    return "".join(f'<path stroke="{color}" stroke-width="{size:g}" d="{"".join(d)}"/>'
                   for (color, size), d in groups.items())

def draw(levels, cols, theme, text):
    """Two moving strokes: the snake, and a trail behind it painted with the finished picture."""
    ramp, ink, body = theme
    word = phrase(text, cols)
    path = [(x, 3) for x in range(-BODY - 1, -1)] + route(word | {c for c, v in levels.items() if v}, cols)
    walk = 70
    secs = round((len(path) - 1) / 22 / walk * 100, 1)
    big = DOT * 2 + 1.6
    before = {c: (ramp[levels.get(c, 0)], big if c in word else DOT * 2) for c in sorted(set(levels) | word)}
    after = {c: (ink, big) if c in word else (ramp[0], DOT * 2 + .6) for c in before}
    line = "M" + "L".join(f"{x * STEP} {y * STEP}" for x, y in path)
    length, long = (len(path) - 1) * STEP, BODY * STEP
    w, h = (cols - 1) * STEP + PAD * 2, (ROWS - 1) * STEP + EDGE * 2
    box = f'x="{-PAD}" y="{-EDGE}" width="{w}" height="{h}"'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-EDGE} {w} {h}" fill="none" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="A snake eats a year of contributions and leaves the words {text}">
<style>
.t{{stroke-dasharray:{length};animation:t {secs}s linear infinite}}
.s{{stroke-dasharray:{long} {length * 2};animation:s {secs}s linear infinite}}
@keyframes t{{0%{{stroke-dashoffset:{length};opacity:1}}{walk}%,96%{{stroke-dashoffset:0;opacity:1}}100%{{stroke-dashoffset:0;opacity:0}}}}
@keyframes s{{0%{{stroke-dashoffset:{long}}}{walk}%,100%{{stroke-dashoffset:{long - length}}}}}
@media (prefers-reduced-motion:reduce){{.t{{animation:none}}.s{{display:none}}}}
</style>
<defs><pattern id="p" patternUnits="userSpaceOnUse" {box} viewBox="{-PAD} {-EDGE} {w} {h}">{dots(after)}</pattern><path id="l" d="{line}"/></defs>
{dots(before)}
<use href="#l" class="t" stroke="url(#p)" stroke-width="15" stroke-linecap="butt"/>
<use href="#l" class="s" stroke="{body}" stroke-width="{DOT * 2}"/>
</svg>''', secs

if __name__ == "__main__":
    login, out, text = sys.argv[1:4]
    levels, cols = fetch(login)
    os.makedirs(out, exist_ok=True)
    for name, theme in THEMES.items():
        svg, secs = draw(levels, cols, theme, text)
        with open(os.path.join(out, f"snake-{name}.svg"), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        print(name, len(svg), "bytes,", secs, "s loop")
