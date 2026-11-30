#!/usr/bin/env python3
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ASSETS = Path(__file__).resolve().parent
CARD_FIELDS = {"card_id", "task", "question", "candidate_perspective", "evaluation_text"}
ANNOTATORS = ("A1", "A2")
TASKS = ("reference_fit", "response_match")
RUBRIC = "plain-language-v1"
PACKAGE = "completeness-reference-development-v1"


def read_cards(path):
    cards = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not cards or any(set(card) != CARD_FIELDS or card["task"] not in TASKS for card in cards):
        raise ValueError("The input must contain blinded cards with the expected fields.")
    if len({card["card_id"] for card in cards}) != len(cards):
        raise ValueError("Card IDs must be unique.")
    return cards


def safe_json(payload):
    return json.dumps(payload, ensure_ascii=True).replace(
        "<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def card_digest(cards):
    canonical = json.dumps(cards, sort_keys=True, ensure_ascii=False)
    return sha256(canonical.encode()).hexdigest()


def render_page(assets, cards, annotator, package):
    payload = {"package": package, "annotator": annotator, "input_sha256": card_digest(cards),
               "rubric_version": RUBRIC, "cards": cards}
    template = (assets / "tool.html").read_text()
    core = (assets / "core.js").read_text().replace("__PAYLOAD__", safe_json(payload))
    return template.replace("__CORE__", core).replace("__UI__", (assets / "ui.js").read_text())


def build(cards_path, assets, output, package=PACKAGE):
    cards = read_cards(cards_path)
    instructions = (assets / "instructions.txt").read_bytes()
    archive = output.with_suffix(".zip")
    if archive.exists() or output.exists():
        raise FileExistsError(f"Choose a new output path. {output} or {archive} already exists.")
    output.mkdir(parents=True)
    for annotator in ANNOTATORS:
        html = render_page(assets, cards, annotator, package)
        (output / f"annotator_{annotator}.html").write_text(html)
    (output / "START_HERE.txt").write_bytes(instructions)
    counts = {task: sum(card["task"] == task for card in cards) for task in TASKS}
    manifest = {"cards": len(cards), "input_sha256": card_digest(cards), "annotators": ANNOTATORS,
                "package": package, **counts, "human_annotations_completed": 0, "rubric_version": RUBRIC}
    (output / "pack-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    with ZipFile(archive, "x", ZIP_DEFLATED) as pack:
        for path in sorted(output.iterdir()):
            pack.write(path, f"{output.name}/{path.name}")
    print(json.dumps({"archive": str(archive), "cards": len(cards), "bytes": archive.stat().st_size}))


def main():
    parser = argparse.ArgumentParser(description="Build two offline annotation packs from blinded cards.")
    parser.add_argument("--cards", type=Path, required=True)
    parser.add_argument("--assets", type=Path, default=ASSETS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--package", default=PACKAGE)
    parser.add_argument("--preview", action="store_true", help="Write one standalone HTML preview.")
    args = parser.parse_args()
    if args.preview:
        cards = read_cards(args.cards)
        args.output.write_text(render_page(args.assets, cards, "Preview", "example-cards"))
    else:
        build(args.cards, args.assets, args.output, args.package)


if __name__ == "__main__":
    main()
