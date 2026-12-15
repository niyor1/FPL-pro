"""Generate an offline blinded preference form and score completed responses locally."""

import argparse
import json
from collections import Counter
from html import escape
from pathlib import Path

from src.core import OUT, ROOT, digest, read, require, save

FOLDER = OUT / "reserved-runs"


def player(label, p):
    return (
        "<tr>"
        + "".join(
            f"<td>{escape(str(x))}</td>"
            for x in [
                label + " " + str(p["id"]),
                p["xp"],
                f"£{p['bank'] / 10:.1f}m",
                p["form"],
                p["xg"],
                p["points"],
            ]
        )
        + "</tr>"
    )


def form(rows):
    blocks = []
    for n, row in enumerate(rows, 1):
        evidence = row["evidence"]
        options = [
            *enumerate(row["options"], 1),
            (0, "Equally useful"),
            (-1, "Neither helps me decide"),
        ]
        choices = "".join(
            f'<label><input type="radio" name="{row["id"]}" value="{i}" required> {escape(text)}</label>'
            for i, text in options
        )
        blocks.append(f"""<fieldset><legend>Comparison {n} of {len(rows)} · {evidence["weeks"]} gameweeks</legend>
        <div><table><thead><tr><th>Player</th><th>Forecast</th><th>Bank</th><th>Form</th><th>Season xG</th><th>Points</th></tr></thead>
        <tbody>{player("Pick", evidence["choice"])}{player("Alternative", evidence["runner_up"])}</tbody></table></div>{choices}</fieldset>""")
    template = (ROOT / "src/eval/review.html").read_text()
    return template.replace("{{questions}}", "\n".join(blocks)).replace(
        "{{digest}}", digest(rows)
    )


def score(rows, key, response):
    require(response.get("survey") == digest(rows), "Wrong survey version")
    ratings = response["ratings"]
    require(
        set(ratings) == set(key) == {r["id"] for r in rows},
        "Incomplete or duplicate review",
    )
    votes = Counter()
    abstain = Counter()
    for r in rows:
        code = r["id"]
        answer = ratings[code]
        require(
            type(answer) is int and -1 <= answer <= len(r["options"]), "Invalid option"
        )
        if answer <= 0:
            abstain["tie" if answer == 0 else "neither"] += 1
            continue
        for name, position in key[code].items():
            votes[name] += int(position == answer)
    return dict(
        n=len(rows),
        decisive=len(rows) - sum(abstain.values()),
        other=dict(abstain),
        preferred=dict(votes),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", nargs="?", type=Path)
    args = parser.parse_args()
    rows = read(FOLDER / "review-template.json")
    if args.response:
        report = score(rows, read(FOLDER / "review-key.json"), read(args.response))
        print(json.dumps(report, indent=2))
    else:
        save(FOLDER / "review.html", form(rows))
        print(FOLDER / "review.html")
