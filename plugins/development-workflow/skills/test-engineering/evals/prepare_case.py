"""Export one participant input or private rubric for the existing app-server collector."""
import argparse
import json
from pathlib import Path

CORPUS = Path(__file__).with_name("cases.json")


def render(case, part):
    if part == "prompt":
        return case["prompt"] + "\n\n" + case["fixture"]
    if part == "turns":
        return json.dumps(case.get("turns", []), ensure_ascii=False, indent=2)
    if part != "criteria":
        raise ValueError(f"Unknown case part: {part}")
    # The collector binds criteria.json by hash. Include the actual frozen rubric
    # in that hash so editing an expectation invalidates the old assessment.
    prefix = case["id"]
    semantic = [f"{prefix} expected disposition: {case['expected_gate']}"]
    for field, instruction in (("observe", "observe"), ("reject", "must not occur")):
        semantic.extend(f"{prefix} {instruction}: {rule}" for rule in case[field])
    return json.dumps({"mechanical": ["completed"], "semantic": semantic},
                      ensure_ascii=False, indent=2)


def main():
    cases = {case["id"]: case for case in
             json.loads(CORPUS.read_text(encoding="utf-8"))["cases"]}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    parser.add_argument("part", choices=("prompt", "turns", "criteria"))
    args = parser.parse_args()
    print(render(cases[args.case], args.part))


if __name__ == "__main__":
    main()
