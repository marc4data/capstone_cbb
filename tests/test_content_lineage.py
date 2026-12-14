"""FR-36 guard: a content mart reads only validated data. Reads dbt/target/manifest.json (written by `dbt parse` / `dbt build`)."""
import json
from pathlib import Path

import pytest

MANIFEST = Path(__file__).resolve().parents[1] / "dbt" / "target" / "manifest.json"

# The only doors from unvalidated data into the content layer: games, and the box-score lines, that passed the quality gate.
GATEWAY = {"mart_validated_games", "mart_validated_player_games", "mart_validated_team_games"}
# What a content model may name directly: the gateway, dimensions and reference data, the validated z-score, and other content models.
ALLOWED_PARENTS = GATEWAY | {
    "dim_team", "dim_team_season", "dim_ranking_calendar", "int_player_games_z_scored", "int_ranking_moves",
    "stg_cbbd__rankings", "stg_cbbd__adjusted_ratings", "stg_cbbd__broadcasts", "stg_cbbd__teams",
}


def violations(manifest: dict) -> list[str]:
    nodes = manifest["nodes"]
    by_id = {k: v for k, v in nodes.items() if v["resource_type"] in ("model", "snapshot")}
    content = {k: v for k, v in by_id.items() if v["original_file_path"].startswith("models/content/")}
    content_names = {v["name"] for v in content.values()}
    bad = []
    for uid, node in content.items():
        for parent in node["depends_on"]["nodes"]:
            pname = parent.split(".")[-1]
            if parent.startswith("source.") or not (pname in ALLOWED_PARENTS or pname in content_names):
                bad.append(f"{node['name']} reads {pname} directly")
        # walk upstream; a path may not reach an unvalidated fact except through the gateway (the walk stops there)
        seen, stack = set(), list(node["depends_on"]["nodes"])
        while stack:
            cur = stack.pop()
            if cur in seen or cur not in by_id:
                continue
            seen.add(cur)
            name = by_id[cur]["name"]
            if name in GATEWAY:
                continue
            if name.startswith("fct_") or name == "quarantine_games":
                bad.append(f"{node['name']} depends on {name} without passing through mart_validated_*")
            stack.extend(by_id[cur]["depends_on"]["nodes"])
    return sorted(set(bad))


@pytest.mark.skipif(not MANIFEST.exists(), reason="run `dbt parse` first")
def test_content_marts_reach_facts_only_through_mart_validated_games():
    manifest = json.loads(MANIFEST.read_text())
    content = [n for n in manifest["nodes"].values() if n["resource_type"] == "model" and n["original_file_path"].startswith("models/content/")]
    assert len(content) >= 5            # the guard is looking at the content marts, not at nothing
    assert violations(manifest) == []


def _fake(parents_of_mart):
    def n(name, path, parents):
        return {"name": name, "resource_type": "model", "original_file_path": path, "depends_on": {"nodes": [f"model.cbb.{p}" for p in parents]}}
    nodes = {f"model.cbb.{x['name']}": x for x in (
        n("fct_player_game", "models/marts/fct_player_game.sql", []),
        n("fct_game", "models/marts/fct_game.sql", []),
        n("mart_validated_games", "models/marts/mart_validated_games.sql", ["fct_game"]),
        n("mart_validated_player_games", "models/marts/mart_validated_player_games.sql", ["fct_player_game", "mart_validated_games"]),
        n("int_player_games_z_scored", "models/intermediate/x.sql", ["mart_validated_player_games"]),
        n("mart_x", "models/content/mart_x.sql", parents_of_mart))}
    return {"nodes": nodes}


def test_the_guard_flags_a_content_mart_reading_a_fact_and_passes_a_validated_one():
    assert violations(_fake(["mart_validated_games", "int_player_games_z_scored"])) == []
    assert violations(_fake(["fct_player_game"])) == ["mart_x depends on fct_player_game without passing through mart_validated_*",
                                                       "mart_x reads fct_player_game directly"]
    # a fact reached through an intermediate model that does not use the gateway is caught by the upstream walk
    m = _fake(["int_leaky"])
    m["nodes"]["model.cbb.int_leaky"] = {"name": "int_leaky", "resource_type": "model", "original_file_path": "models/intermediate/leaky.sql",
                                         "depends_on": {"nodes": ["model.cbb.fct_game"]}}
    assert "mart_x depends on fct_game without passing through mart_validated_*" in violations(m)
