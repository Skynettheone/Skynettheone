"""Draw the snake that eats a year of contributions and leaves a phrase behind.

Usage: GITHUB_TOKEN=... python scripts/snake.py <login> <out_dir> <phrase>
"""
import json
import os
import sys
import urllib.request
from collections import deque

ROWS, STEP, DOT, PAD = 7, 16, 5, 8
BODY = 7
SPEED = 12  # dots a second: five frames each at 60 Hz, so turns stay smooth
WALK = 88  # percent of the loop spent moving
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

def walk(path, cells, limit=10**6):
    """Every dot the snake can reach without touching the part of its body that has not moved on yet."""
    busy = {cell: BODY - i for i, cell in enumerate(reversed(path[-BODY:]))}
    seen, dist, queue = {path[-1]: None}, {path[-1]: 0}, deque([path[-1]])
    while queue and len(seen) <= limit:
        cell = queue.popleft()
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            n = (cell[0] + dx, cell[1] + dy)
            if n in cells and n not in seen and busy.get(n, 0) <= dist[cell] + 1:
                seen[n], dist[n] = cell, dist[cell] + 1
                queue.append(n)
    return seen, dist

def leg(path, goals, cells, cols):
    """Steps to the nearest goal, favouring the left and skipping goals that would box the snake in."""
    seen, dist = walk(path, cells)
    def steps(cell):
        out = []
        while cell != path[-1]:
            out.append(cell)
            cell = seen[cell]
        return out[::-1]
    edge = min(x for x, _ in goals)
    ranked = sorted(goals & seen.keys(), key=lambda c: (dist[c] + 1.5 * (c[0] - edge), c))
    for cell in ranked:
        way = steps(cell)
        if len(walk(path[-BODY:] + way, cells, BODY)[0]) > BODY or (cell[0] == cols - 1 and goals <= set(way)):
            return way
    if ranked:
        return steps(ranked[0])
    if len(seen) > 1 and len(path) < 2000:
        return steps(list(seen)[-1])  # boxed in: walk on until the tail clears
    x, y = path[-1]
    near = [c for c in cells if abs(c[0] - x) + abs(c[1] - y) == 1]
    return [max(near, key=lambda c: path[::-1].index(c) if c in path else len(path))]  # last resort: cross the tail

def route(targets, cells, cols):
    """Enter on the left, walk to the nearest target favouring the left, leave on the right."""
    path, left = [(x, 3) for x in range(-BODY - 1, 0)], set(targets)
    while left:
        path += leg(path, left, cells, cols)
        left -= set(path)
    while path[-1][0] < cols - 1:
        path += leg(path, {c for c in cells if c[0] == cols - 1}, cells, cols)
    while path[-1][0] < cols + BODY + 1:
        path.append((path[-1][0] + 1, path[-1][1]))
    return path

def draw(levels, cols, theme, text):
    """Plain circles that change colour in batches while the body hides them: the cheapest to paint per frame."""
    ramp, ink, body = theme
    word = phrase(text, cols)
    cells = set(levels) | word
    path = route(word | {c for c, v in levels.items() if v}, cells, cols)
    total = len(path) - 1
    secs = round(total / SPEED / WALK * 100, 1)
    first = {}
    for i, cell in enumerate(path):
        first.setdefault(cell, i)
    groups = {}
    for x, y in sorted(cells):
        before = ramp[levels.get((x, y), 0)]
        after, r = (ink, DOT + .8) if (x, y) in word else (ramp[0], DOT)
        batch = first[x, y] // (BODY - 1) if before != after else None
        groups.setdefault((batch, before, after), []).append(f'<circle cx="{x * STEP}" cy="{y * STEP}" r="{r:g}"/>')
    css, dots = [], []
    for n, ((batch, before, after), at) in enumerate(groups.items()):
        moves = ""
        if batch is not None:
            t = min((batch + 1) * (BODY - 1) - 1, total) / total * WALK
            css.append(f"@keyframes c{n}{{0%,{t:.2f}%{{fill:{before}}}{t + .1:.2f}%,97%{{fill:{after}}}100%{{fill:{before}}}}}")
            moves = f' class="c" style="animation-name:c{n}"'
        dots.append(f'<g fill="{after}"{moves}>{"".join(at)}</g>')
    line = "M" + "L".join(f"{x * STEP} {y * STEP}" for x, y in path)
    length, long = total * STEP, BODY * STEP
    w, h = (cols - 1) * STEP + PAD * 2, (ROWS - 1) * STEP + PAD * 2
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-PAD} {w} {h}" role="img" aria-label="A snake eats a year of contributions and leaves the words {text}">
<style>
.c{{animation:{secs}s linear infinite}}
.s{{fill:none;stroke:{body};stroke-width:{DOT * 2};stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:{long} {length * 2};animation:s {secs}s linear infinite}}
@keyframes s{{0%{{stroke-dashoffset:{long}}}{WALK}%,100%{{stroke-dashoffset:{long - length}}}}}
{"".join(css)}
@media (prefers-reduced-motion:reduce){{.c{{animation:none}}.s{{display:none}}}}
</style>
{"".join(dots)}
<path class="s" d="{line}"/>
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
