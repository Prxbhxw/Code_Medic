from pathlib import Path

import pytest

from app.services.offline import chat_reply, review
from app.services.shortest_paths import plan_repairs
from examples.shortest_path import shortest_path

SOURCE = (
    Path(__file__).with_name("shortest_path_input.txt").read_text(encoding="utf-8-sig")
)


def test_dijkstra_repair_and_evidence():
    result = review(SOURCE)
    repair = result["repair"]
    expected = (Path(__file__).parents[1] / "examples/shortest_path.py").read_text(
        encoding="utf8"
    )
    assert repair["improved_code"] == expected
    assert "Incorrect shortest-path count" in str(repair["forward"])
    assert "ways[v] = ways[u]" in str(repair["backward"])
    assert "Contradiction" in repair["proofs"][0]
    assert not plan_repairs(expected).edits
    assert "elif new_dist == dist[v]:" in chat_reply(SOURCE)


def test_renamed_variables_blank_lines_and_nonmatching_loop():
    renamed = (
        SOURCE.replace("ways", "counts")
        .replace("new_dist", "candidate")
        .replace("\n", "\n\n")
    )
    assert "counts[v] = counts[u]" in review(renamed)["repair"]["improved_code"]
    assert not plan_repairs(SOURCE.replace("<= dist[v]", "> dist[v]")).edits


def test_sample_result(capsys):
    edges = [
        (0, 1, 4),
        (0, 2, 2),
        (1, 2, 1),
        (1, 3, 5),
        (2, 3, 8),
        (2, 4, 10),
        (3, 5, 2),
        (4, 5, 3),
    ]
    shortest_path(6, edges, 0)
    output = capsys.readouterr().out
    distances, rest = output.split("Number of Shortest Paths:")
    counts, paths = rest.split("Paths:")
    assert [int(row.split("=")[1]) for row in distances.splitlines() if "=" in row] == [
        0,
        4,
        2,
        9,
        12,
        11,
    ]
    assert counts.strip().splitlines() == [f"{i} : 1" for i in range(6)]
    assert "5 : [0, 1, 3, 5]" in paths


def test_tied_prefixes_and_unreachable(capsys):
    shortest_path(6, [(0, 1, 1), (0, 2, 1), (1, 3, 1), (2, 3, 1), (3, 4, 1)], 0)
    output = capsys.readouterr().out
    assert "3 : 2\n4 : 2\n5 : 0" in output
    assert "5 : []" in output
    with pytest.raises(ValueError):
        shortest_path(2, [(0, 1, 0)], 0)
