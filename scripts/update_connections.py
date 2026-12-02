import os
import re
from datetime import date, timedelta
from pathlib import Path


FILE = Path("_data/connections.yml")

# Reference puzzle for calculating dates
BASE_GAME = 1177
BASE_DATE = date(2026, 8, 31)


def parse_results(results):
    """Extract puzzle information from shared results."""

    match = re.search(r"Puzzle\s*#(\d+)", results)

    if not match:
        raise ValueError("No puzzle number found")

    game = int(match.group(1))

    game_date = BASE_DATE + timedelta(
        days=game - BASE_GAME
    )

    rows = re.findall(
        r"(?m)^[🟨🟩🟦🟪]{4}[ \t\r]*$",
        results
    )
    rows = [row.strip() for row in rows]

    if not 1 <= len(rows) <= 7:
        raise ValueError("Invalid number of puzzle rows")

    mistakes = sum(
        len(set(row)) > 1 for row in rows
    )

    return game, game_date, mistakes, rows


def update_yaml(game, game_date, mistakes, rows):
    """Insert a new game into the existing YAML file."""

    content = FILE.read_text(encoding="utf-8")

    # Prevent duplicate entries
    if re.search(
        rf"(?m)^- game:\s*{game}\s*$", content
    ):
        print(f"Game {game} already exists")
        return

    # Construct the new YAML entry
    entry = (
        f"- game: {game}\n"
        f"  date: {game_date}\n"
        f"  mistakes: {mistakes}\n"
        f"  rows:\n"
    )

    for row in rows:
        entry += f'    - "{row}"\n'

    entry += "\n"

    # Find the correct position in descending game order
    existing_games = list(
        re.finditer(r"(?m)^- game:\s*(\d+)[ \t]*$", content)
    )

    for existing in existing_games:
        if game > int(existing.group(1)):
            position = existing.start()
            content = (
                content[:position]
                + entry
                + content[position:]
            )
            break
    else:
        content = content.rstrip() + "\n\n" + entry

    FILE.write_text(content, encoding="utf-8")

    print(f"Added Connections game {game}")


def main():
    results = os.environ["CONNECTIONS_RESULTS"]

    game, game_date, mistakes, rows = parse_results(
        results
    )

    update_yaml(game, game_date, mistakes, rows)


if __name__ == "__main__":
    main()