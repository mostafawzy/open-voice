#!/usr/bin/env python3
"""Sync curriculum data from dist/*.js into src/open_voice/curriculum/catalog.json.

Uses Node.js to evaluate the frontend JS source files cleanly so the Python
multi-agent backend shares the exact same single source of truth.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT / "dist"
OUT_PATH = ROOT / "src" / "open_voice" / "curriculum" / "catalog.json"

SCENARIO_ENRICHMENTS: dict[str, dict] = {
    "opinion": {
        "pal_id": "finn",
        "cefr_level": "A2-B1",
        "goals": [
            "State a clear choice between the guest talk and the workshop",
            "Give at least one explicit reason supporting the choice",
            "Provide a concrete example of how it would work",
            "Address the concern about including beginners",
        ],
        "hidden_constraint": (
            "Some members are worried your choice will exclude beginners. "
            "How would you make it work for them?"
        ),
        "rubric_criteria": [
            "Clear recommendation",
            "Explicit reasoning (because / since / so that)",
            "Concrete example",
            "Inclusive adaptation for beginners",
        ],
    },
    "interview": {
        "pal_id": "teddy",
        "cefr_level": "B1-B2",
        "goals": [
            "Own your personal contribution using 'I' or 'my'",
            "Explain the reasoning behind your approach",
            "Describe a concrete action or testing detail",
            "Translate the impact for a nontechnical listener",
        ],
        "hidden_constraint": (
            "Imagine you're explaining that contribution to someone outside your field. "
            "What impact would you highlight?"
        ),
        "rubric_criteria": [
            "Individual ownership (STAR action)",
            "Technical or decision rationale",
            "Measurable or concrete example",
            "Audience-adapted impact summary",
        ],
    },
    "team": {
        "pal_id": "sunny",
        "cefr_level": "B1-B2",
        "goals": [
            "Flag the reliability risk clearly without hiding the problem",
            "Recommend a realistic demo plan with reasoning",
            "Give a concrete detail or next step for the missing feature",
            "Respond calmly when the manager pushes back for the client",
        ],
        "hidden_constraint": (
            "The manager says the client specifically asked to see the unreliable feature. "
            "What would you clarify or propose?"
        ),
        "rubric_criteria": [
            "Transparent risk communication",
            "Solution-oriented recommendation with reason",
            "Concrete delivery proposal",
            "Professional pushback handling",
        ],
    },
}

NODE_EXTRACTOR = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const distDir = process.argv[1];
const sandbox = {
  console,
  localStorage: { getItem: () => null, setItem: () => {} },
};
vm.createContext(sandbox);

for (const file of ['curriculum.js', 'expansion.js', 'locale.js']) {
  const code = fs.readFileSync(path.join(distDir, file), 'utf8');
  vm.runInContext(code, sandbox, { filename: file });
}

const appCode = fs.readFileSync(path.join(distDir, 'app.js'), 'utf8');
const match = appCode.match(/const scenarios = (\[[\s\S]*?\n\]);/);
if (!match) {
  throw new Error('Could not extract scenarios from dist/app.js');
}
const scenarios = vm.runInNewContext('(' + match[1] + ')');

const extracted = vm.runInContext(`({
  pals,
  worlds,
  stages,
  egyptian: Object.fromEntries(egyptian.entries()),
  arabicHelp
})`, sandbox);

process.stdout.write(JSON.stringify({ ...extracted, scenarios }));
"""


def build_catalog() -> dict:
    proc = subprocess.run(
        ["node", "-e", NODE_EXTRACTOR, str(DIST_DIR)],
        check=True,
        capture_output=True,
        text=True,
    )
    raw = json.loads(proc.stdout)
    egyptian: dict[str, str] = raw["egyptian"]
    arabic_help: dict[str, str] = raw["arabicHelp"]

    pals: dict[str, dict] = {}
    for pal_id, (name, role, line) in raw["pals"].items():
        pals[pal_id] = {
            "id": pal_id,
            "name": name,
            "role": role,
            "masri_role": egyptian.get(role, role),
            "line": line,
            "masri_line": egyptian.get(line, line),
        }

    stages = [
        {
            "id": stage_id,
            "name": name,
            "masri_name": egyptian.get(name, name),
            "level": level,
            "world_ids": world_ids,
        }
        for stage_id, name, level, world_ids in raw["stages"]
    ]

    worlds = []
    for world in raw["worlds"]:
        units = []
        for unit_name, items in world["units"]:
            lessons = []
            for item in items:
                lesson_id, title, skill, pal_id, model, question, options, correct_index, prompt = item
                lessons.append(
                    {
                        "id": lesson_id,
                        "title": title,
                        "masri_title": egyptian.get(title, title),
                        "skill": skill,
                        "pal_id": pal_id,
                        "world_id": world["id"],
                        "unit_name": unit_name,
                        "cefr_level": world["level"],
                        "model": model,
                        "question": question,
                        "options": options,
                        "correct_index": correct_index,
                        "prompt": prompt,
                        "masri_hint": arabic_help.get(lesson_id, ""),
                    }
                )
            units.append(
                {
                    "name": unit_name,
                    "masri_name": egyptian.get(unit_name, unit_name),
                    "lessons": lessons,
                }
            )
        worlds.append(
            {
                "id": world["id"],
                "name": world["name"],
                "masri_name": egyptian.get(world["name"], world["name"]),
                "level": world["level"],
                "color": world["color"],
                "icon": world["icon"],
                "summary": world["summary"],
                "masri_summary": egyptian.get(world["summary"], world["summary"]),
                "units": units,
            }
        )

    scenarios = []
    for sc in raw["scenarios"]:
        enrichment = SCENARIO_ENRICHMENTS.get(sc["id"], {})
        scenarios.append(
            {
                "id": sc["id"],
                "title": sc["title"],
                "topic": sc["topic"],
                "time_minutes": sc["time"],
                "prompt": sc["prompt"],
                "example": sc["example"],
                "follow_up": sc["follow"],
                "pal_id": enrichment.get("pal_id", "teddy"),
                "cefr_level": enrichment.get("cefr_level", "A2-B1"),
                "goals": enrichment.get("goals", []),
                "hidden_constraint": enrichment.get("hidden_constraint", sc["follow"]),
                "rubric_criteria": enrichment.get("rubric_criteria", []),
            }
        )

    return {
        "pals": pals,
        "stages": stages,
        "worlds": worlds,
        "scenarios": scenarios,
    }


def main() -> None:
    catalog = build_catalog()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lesson_count = sum(
        len(unit["lessons"]) for world in catalog["worlds"] for unit in world["units"]
    )
    print(
        f"Synced {len(catalog['pals'])} pals, {len(catalog['stages'])} stages, "
        f"{len(catalog['worlds'])} worlds, {lesson_count} lessons, "
        f"{len(catalog['scenarios'])} scenarios -> {OUT_PATH.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
