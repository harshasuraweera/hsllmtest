"""Generate a draft without overwriting the reviewed regression set."""

import argparse
from pathlib import Path

import hsgolden


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--gemini", action="store_true")
    args = parser.parse_args(argv)
    draft = Path("draft.json")
    if draft.exists() or draft.is_symlink():
        parser.error("Move your existing draft.json before generating another draft.")
    cases = hsgolden.generate(
        args.document, args.count, model="gemini" if args.gemini else None
    )
    cases.save(draft)
    print(f"Review {len(cases)} draft cases in {draft} before adopting them.")


if __name__ == "__main__":
    main()
