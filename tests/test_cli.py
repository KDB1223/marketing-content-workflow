from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from mcw.cli import main
from mcw.scoring.rubric import DIMENSIONS, OFFLINE_SCORE_NOTE
from mcw.store import (
    APPROVALS_INVENTORY_NOTE,
    FACTS_INVENTORY_NOTE,
    FINDINGS_INVENTORY_NOTE,
    PROMPTS_INVENTORY_NOTE,
    REPORTS_INVENTORY_NOTE,
)


def test_offline_commands(briefs_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "artifacts"
    code = main(
        [
            "run",
            str(briefs_dir / "sunscreen-xhs.yaml"),
            "--mock",
            "--run-id",
            "demo-sunscreen",
            "--out",
            str(out),
            "--variants",
            "3",
        ]
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "run_id: demo-sunscreen" in captured.out
    assert "离线内容分" in captured.out
    root = out / "runs" / "demo-sunscreen"
    drafts = json.loads((root / "drafts.json").read_text(encoding="utf-8"))
    checklist = json.loads((root / "checklist.json").read_text(encoding="utf-8"))
    assert len(drafts["drafts"]) == 3
    assert len(checklist["items"]) == 3
    assert (root / "report.md").is_file()
    assert OFFLINE_SCORE_NOTE in (root / "report.md").read_text(encoding="utf-8")

    code = main(["score", "--fixtures"])
    assert code == 0
    scored = capsys.readouterr().out
    assert "clean-xiaohongshu" in scored
    assert "| ok" in scored

    code = main(["score", "--run", "demo-sunscreen", "--version", "v1", "--out", str(out)])
    assert code == 0
    assert "总分100" in capsys.readouterr().out.replace(" ", "")

    code = main(
        [
            "run",
            str(briefs_dir / "sunscreen-xhs.yaml"),
            "--mock",
            "--continue-run",
            "demo-sunscreen",
            "--out",
            str(out),
            "--reviewer",
            "林可",
            "--comment",
            "保留声明",
            "--approval",
            str(Path(__file__).parents[1] / "examples" / "approval-approved.json"),
        ]
    )
    assert code == 0
    capsys.readouterr()
    code = main(["list-versions", "demo-sunscreen", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "v1" in listing and "v2" in listing
    assert "保留声明" in listing
    assert "approved" in listing

    code = main(
        ["compare", "demo-sunscreen", "--left", "v1", "--right", "v2", "--out", str(out)]
    )
    assert code == 0
    compared = capsys.readouterr().out
    assert "版本对照" in compared
    assert "不能当成转化提升" in compared
    assert (root / "compare-v1-v2.md").is_file()


def test_score_single_draft(briefs_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    draft = tmp_path / "draft.txt"
    draft.write_text("只有一句话，没有卖点。\n", encoding="utf-8")
    code = main(
        [
            "score",
            "--brief",
            str(briefs_dir / "fitness-douyin.yaml"),
            "--draft",
            str(draft),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "offline_content_score"
    assert payload["not_business_conversion"] is True
    assert payload["dimensions"]["selling_point_accuracy"]["score"] < 100


def test_mock_flag_ignores_missing_key(
    briefs_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MCW_LLM_API_KEY", raising=False)
    code = main(
        [
            "run",
            str(briefs_dir / "kidsnack-ecommerce.json"),
            "--mock",
            "--run-id",
            "snack",
            "--out",
            str(tmp_path),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["backend"] == "mock"
    blob = json.dumps(
        json.loads((tmp_path / "runs" / "snack" / "prompts.json").read_text(encoding="utf-8")),
        ensure_ascii=False,
    )
    assert "sk-" not in blob


def test_live_backend_requires_a_key(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], briefs_dir: Path) -> None:
    monkeypatch.delenv("MCW_LLM_API_KEY", raising=False)
    code = main(["run", str(briefs_dir / "sunscreen-xhs.yaml"), "--run-id", "needs-key"])
    assert code == 2
    assert "MCW_LLM_API_KEY" in capsys.readouterr().err


def test_rejects_path_like_run_id(briefs_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        ["run", str(briefs_dir / "sunscreen-xhs.yaml"), "--mock", "--run-id", "../escape"]
    )
    assert code == 2
    assert "run id" in capsys.readouterr().err


def _latest_record(out: Path, run_id: str) -> dict:
    history = json.loads((out / "runs" / run_id / "versions.json").read_text(encoding="utf-8"))
    return history["versions"][-1]


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _set_latest_created_at(out: Path, run_id: str, created_at: str) -> None:
    path = out / "runs" / run_id / "versions.json"
    history = json.loads(path.read_text(encoding="utf-8"))
    history["versions"][-1]["created_at"] = created_at
    _write_json(path, history)


def test_list_runs_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["list-runs", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有运行" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert captured.err == ""

    code = main(["list-runs", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["runs"] == []
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    present = tmp_path / "present"
    (present / "runs").mkdir(parents=True)
    code = main(["list-runs", "--out", str(present)])
    assert code == 0
    assert "没有运行" in capsys.readouterr().out

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["list-runs", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有运行" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert "nope" not in captured.out


def test_list_runs_inventory_skips_junk(
    briefs_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "artifacts"
    approval = Path(__file__).parents[1] / "examples" / "approval-approved.json"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "run-sun",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "run",
                str(briefs_dir / "coffee-wechat.yaml"),
                "--mock",
                "--run-id",
                "run-coffee",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()

    sun = _latest_record(out, "run-sun")
    coffee = _latest_record(out, "run-coffee")
    code = main(["list-runs", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "run-sun" in listing
    assert "run-coffee" in listing
    assert "sunscreen-xhs" in listing
    assert "coffee-wechat" in listing
    assert "versions 1" in listing
    assert "| v1 |" in listing
    assert "approval pending" in listing
    assert "小红书" not in listing
    assert "微信公众号" not in listing
    assert f"overall {sun['overall_score']}" in listing
    assert f"overall {coffee['overall_score']}" in listing
    assert OFFLINE_SCORE_NOTE in listing

    (out / "runs" / "empty-junk").mkdir()
    bad = out / "runs" / "bad-json"
    bad.mkdir()
    (bad / "manifest.json").write_text("{not json", encoding="utf-8")
    (bad / "versions.json").write_text("{not json", encoding="utf-8")
    shape = out / "runs" / "bad-shape"
    shape.mkdir()
    _write_json(shape / "manifest.json", {"run_id": "bad-shape", "brief_id": "x"})
    (shape / "versions.json").write_text("[]\n", encoding="utf-8")

    code = main(["list-runs", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "run-sun" in captured.out
    assert "run-coffee" in captured.out
    for junk in ("empty-junk", "bad-json", "bad-shape"):
        assert junk not in captured.out
        assert junk in captured.err
    assert OFFLINE_SCORE_NOTE in captured.out

    code = main(["list-runs", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True
    ids = [row["run_id"] for row in payload["runs"]]
    assert set(ids) == {"run-sun", "run-coffee"}
    assert ids == [row["run_id"] for row in sorted(payload["runs"], key=lambda row: (row["created_at"], row["run_id"]))]
    assert "empty-junk" in payload["skipped"]
    assert "bad-json" in payload["skipped"]
    assert "bad-shape" in payload["skipped"]
    by_id = {row["run_id"]: row for row in payload["runs"]}
    assert by_id["run-sun"]["brief_id"] == "sunscreen-xhs"
    assert by_id["run-sun"]["channel"] == "xiaohongshu"
    assert by_id["run-sun"]["channel_label"] == "小红书"
    assert by_id["run-coffee"]["brief_id"] == "coffee-wechat"
    assert by_id["run-coffee"]["channel"] == "wechat"
    assert by_id["run-coffee"]["channel_label"] == "微信公众号"
    assert by_id["run-sun"]["version_count"] == 1
    assert by_id["run-sun"]["latest_version"] == "v1"
    assert by_id["run-sun"]["approval_status"] == "pending"
    assert by_id["run-sun"]["overall_score"] == sun["overall_score"]
    assert by_id["run-coffee"]["overall_score"] == coffee["overall_score"]
    assert by_id["run-coffee"]["approval_status"] == "pending"

    coffee_path = out / "runs" / "run-coffee" / "versions.json"
    coffee_history = json.loads(coffee_path.read_text(encoding="utf-8"))
    coffee_history["versions"][-1]["overall_score"] = 42
    _write_json(coffee_path, coffee_history)

    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--continue-run",
                "run-sun",
                "--out",
                str(out),
                "--reviewer",
                "林可",
                "--comment",
                "保留声明",
                "--approval",
                str(approval),
            ]
        )
        == 0
    )
    capsys.readouterr()
    code = main(["list-runs", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["not_business_conversion"] is True
    by_id = {row["run_id"]: row for row in payload["runs"]}
    assert set(by_id) == {"run-sun", "run-coffee"}
    assert by_id["run-sun"]["version_count"] == 2
    assert by_id["run-sun"]["latest_version"] == "v2"
    assert by_id["run-sun"]["approval_status"] == "approved"
    assert by_id["run-sun"]["overall_score"] == _latest_record(out, "run-sun")["overall_score"]
    assert by_id["run-coffee"]["version_count"] == 1
    assert by_id["run-coffee"]["latest_version"] == "v1"
    assert by_id["run-coffee"]["approval_status"] == "pending"
    assert by_id["run-coffee"]["overall_score"] == 42
    assert by_id["run-sun"]["channel"] == "xiaohongshu"
    assert by_id["run-sun"]["channel_label"] == "小红书"
    assert by_id["run-coffee"]["channel"] == "wechat"
    assert by_id["run-coffee"]["channel_label"] == "微信公众号"

    _set_latest_created_at(out, "run-sun", "2000-01-01T00:00:00+00:00")
    _set_latest_created_at(out, "run-coffee", "2001-01-01T00:00:00+00:00")
    code = main(["list-runs", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in payload["runs"]] == ["run-sun", "run-coffee"]

    _set_latest_created_at(out, "run-sun", "2000-01-01T00:00:00+00:00")
    _set_latest_created_at(out, "run-coffee", "2000-01-01T00:00:00+00:00")
    code = main(["list-runs", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in payload["runs"]] == ["run-coffee", "run-sun"]


def test_list_runs_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["list-runs", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text

    code = main(["--help"])
    assert code == 0
    parent = capsys.readouterr().out
    assert "list-runs" in parent
    assert "离线总分" in parent


def test_stats_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["stats", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有运行" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert "runs:" not in captured.out
    assert "channels:" not in captured.out
    assert captured.err == ""

    code = main(["stats", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_count"] == 0
    assert payload["version_count"] == 0
    assert payload["briefs"] == []
    assert payload["backends"] == []
    assert payload["channels"] == []
    assert payload["approval"] == {}
    assert payload["approval_groups"] == []
    assert payload["dimension_scores"] == {}
    assert payload["overall_scores"] == {"count": 0, "min": None, "max": None, "mean": None}
    assert payload["skipped"] == []
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    present = tmp_path / "present"
    (present / "runs").mkdir(parents=True)
    code = main(["stats", "--out", str(present)])
    assert code == 0
    assert "没有运行" in capsys.readouterr().out

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["stats", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有运行" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err

    code = main(["stats", "--out", str(junk_only), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_count"] == 0
    assert payload["briefs"] == []
    assert payload["channels"] == []
    assert payload["approval_groups"] == []
    assert payload["skipped"] == ["nope"]
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True


def test_stats_inventory_uses_stored_scores(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = tmp_path / "artifacts"
    approval = Path(__file__).parents[1] / "examples" / "approval-approved.json"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "run-sun",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "run",
                str(briefs_dir / "coffee-wechat.yaml"),
                "--mock",
                "--run-id",
                "run-coffee",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()

    sun = _latest_record(out, "run-sun")
    coffee = _latest_record(out, "run-coffee")
    assert sun["channel"] == "xiaohongshu"
    assert sun["channel_label"] == "小红书"
    assert coffee["channel"] == "wechat"
    assert coffee["channel_label"] == "微信公众号"
    sun_manifest = json.loads((out / "runs" / "run-sun" / "manifest.json").read_text(encoding="utf-8"))
    coffee_manifest = json.loads((out / "runs" / "run-coffee" / "manifest.json").read_text(encoding="utf-8"))
    assert sun_manifest["channel"] == sun["channel"]
    assert sun_manifest["channel_label"] == sun["channel_label"]
    assert coffee_manifest["channel"] == coffee["channel"]
    assert coffee_manifest["channel_label"] == coffee["channel_label"]
    stored = [sun["overall_score"], coffee["overall_score"]]
    sun_scores = _score_summary([sun["overall_score"]])
    coffee_scores = _score_summary([coffee["overall_score"]])
    both_scores = _score_summary(stored)
    code = main(["stats", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "runs: 2" in listing
    assert "versions: 2" in listing
    assert f"approval: pending 2{_score_suffix(both_scores)}" in listing
    assert (
        "briefs: "
        f"coffee-wechat 1{_score_suffix(coffee_scores)}, "
        f"sunscreen-xhs 1{_score_suffix(sun_scores)}"
    ) in listing
    assert f"backends: mock 2{_score_suffix(both_scores)}" in listing
    assert (
        "channels: "
        f"微信公众号 1{_score_suffix(coffee_scores)}, "
        f"小红书 1{_score_suffix(sun_scores)}"
    ) in listing
    assert f"overall: count 2, min {min(stored)}, max {max(stored)}, mean {_mean(stored)}" in listing
    assert f"dimensions: {_dimension_line(_paired_means(sun, coffee))}" in listing
    assert OFFLINE_SCORE_NOTE in listing

    code = main(["stats", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_count"] == 2
    assert payload["version_count"] == 2
    assert payload["approval"] == {"pending": 2}
    assert payload["approval_groups"] == [
        {"status": "pending", "run_count": 2, "overall_scores": both_scores}
    ]
    assert payload["briefs"] == [
        {"brief_id": "coffee-wechat", "run_count": 1, "overall_scores": coffee_scores},
        {"brief_id": "sunscreen-xhs", "run_count": 1, "overall_scores": sun_scores},
    ]
    assert payload["backends"] == [{"backend": "mock", "run_count": 2, "overall_scores": both_scores}]
    assert payload["channels"] == [
        {
            "channel": "wechat",
            "channel_label": "微信公众号",
            "run_count": 1,
            "overall_scores": coffee_scores,
        },
        {
            "channel": "xiaohongshu",
            "channel_label": "小红书",
            "run_count": 1,
            "overall_scores": sun_scores,
        },
    ]
    assert payload["overall_scores"]["count"] == 2
    assert payload["overall_scores"]["min"] == min(stored)
    assert payload["overall_scores"]["max"] == max(stored)
    assert payload["overall_scores"]["mean"] == _mean(stored)
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True
    _assert_dimension_means(payload, [sun["dimension_scores"], coffee["dimension_scores"]])

    (out / "runs" / "empty-junk").mkdir()
    bad = out / "runs" / "bad-json"
    bad.mkdir()
    (bad / "manifest.json").write_text("{not json", encoding="utf-8")
    (bad / "versions.json").write_text("{not json", encoding="utf-8")
    shape = out / "runs" / "bad-shape"
    shape.mkdir()
    _write_json(shape / "manifest.json", {"run_id": "bad-shape", "brief_id": "x"})
    (shape / "versions.json").write_text("[]\n", encoding="utf-8")

    code = main(["stats", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "runs: 2" in captured.out
    for junk in ("empty-junk", "bad-json", "bad-shape"):
        assert junk not in captured.out
        assert f"跳过无效运行目录: {junk}" in captured.err
    assert OFFLINE_SCORE_NOTE in captured.out

    scores_path = out / "runs" / "run-coffee" / "scores.json"
    file_overall = json.loads(scores_path.read_text(encoding="utf-8"))["drafts"][0]["score"]["overall"]
    coffee_path = out / "runs" / "run-coffee" / "versions.json"
    coffee_history = json.loads(coffee_path.read_text(encoding="utf-8"))
    coffee_history["versions"][-1]["overall_score"] = 42
    _write_json(coffee_path, coffee_history)
    assert file_overall != 42

    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--continue-run",
                "run-sun",
                "--out",
                str(out),
                "--reviewer",
                "林可",
                "--comment",
                "保留声明",
                "--approval",
                str(approval),
            ]
        )
        == 0
    )
    capsys.readouterr()
    sun_latest = _latest_record(out, "run-sun")
    coffee_latest = _latest_record(out, "run-coffee")
    assert coffee_latest["overall_score"] == 42
    rolled = [sun_latest["overall_score"], 42]

    def _forbid_rescore(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("stats must not recompute the rubric")

    monkeypatch.setattr("mcw.scoring.rubric.score_text", _forbid_rescore)
    code = main(["stats", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_count"] == 2
    assert payload["version_count"] == 3
    sun_only = _score_summary([sun_latest["overall_score"]])
    coffee_only = _score_summary([42])
    rolled_summary = _score_summary(rolled)
    assert payload["approval"] == {"approved": 1, "pending": 1}
    assert payload["approval_groups"] == [
        {"status": "approved", "run_count": 1, "overall_scores": sun_only},
        {"status": "pending", "run_count": 1, "overall_scores": coffee_only},
    ]
    assert payload["briefs"] == [
        {"brief_id": "coffee-wechat", "run_count": 1, "overall_scores": coffee_only},
        {"brief_id": "sunscreen-xhs", "run_count": 1, "overall_scores": sun_only},
    ]
    assert payload["backends"] == [{"backend": "mock", "run_count": 2, "overall_scores": rolled_summary}]
    assert payload["channels"] == [
        {
            "channel": "wechat",
            "channel_label": "微信公众号",
            "run_count": 1,
            "overall_scores": coffee_only,
        },
        {
            "channel": "xiaohongshu",
            "channel_label": "小红书",
            "run_count": 1,
            "overall_scores": sun_only,
        },
    ]
    assert payload["overall_scores"] == {
        "count": 2,
        "min": min(rolled),
        "max": max(rolled),
        "mean": _mean(rolled),
    }
    assert payload["skipped"] == ["bad-json", "bad-shape", "empty-junk"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    _assert_dimension_means(
        payload,
        [sun_latest["dimension_scores"], coffee_latest["dimension_scores"]],
    )
    assert json.loads(scores_path.read_text(encoding="utf-8"))["drafts"][0]["score"]["overall"] == file_overall

    code = main(["stats", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "runs: 2" in listing
    assert "versions: 3" in listing
    assert (
        "approval: "
        f"approved 1{_score_suffix(sun_only)}, "
        f"pending 1{_score_suffix(coffee_only)}"
    ) in listing
    assert (
        "briefs: "
        f"coffee-wechat 1{_score_suffix(coffee_only)}, "
        f"sunscreen-xhs 1{_score_suffix(sun_only)}"
    ) in listing
    assert f"backends: mock 2{_score_suffix(rolled_summary)}" in listing
    assert (
        "channels: "
        f"微信公众号 1{_score_suffix(coffee_only)}, "
        f"小红书 1{_score_suffix(sun_only)}"
    ) in listing
    assert f"overall: count 2, min {min(rolled)}, max {max(rolled)}, mean {_mean(rolled)}" in listing
    assert listing.split("dimensions: ", 1)[1].splitlines()[0] == _dimension_line(payload["dimension_scores"])
    assert OFFLINE_SCORE_NOTE in listing


def test_stats_text_skips_non_numeric_scores(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "edges"
    _save_index(
        out,
        "approved-run",
        "sunscreen-xhs",
        [
            {
                "version": "v1",
                "created_at": "2024-01-01T00:00:00+00:00",
                "approval_status": "approved",
                "overall_score": True,
                "backend": "",
                "dimension_scores": {"compliance": "nope"},
            }
        ],
    )
    _save_index(
        out,
        "pending-run",
        "coffee-wechat",
        [
            {
                "version": "v1",
                "created_at": "2024-01-02T00:00:00+00:00",
                "approval_status": "pending",
                "overall_score": "42",
                "backend": None,
            }
        ],
    )
    _save_index(
        out,
        "rejected-run",
        "coffee-wechat",
        [
            {
                "version": "v2",
                "created_at": "2024-01-03T00:00:00+00:00",
                "approval_status": "rejected",
                "overall_score": None,
                "dimension_scores": "bad",
            }
        ],
    )
    _save_index(
        out,
        "other-run",
        "zeta-brief",
        [
            {
                "version": "v1",
                "created_at": "2024-01-04T00:00:00+00:00",
                "approval_status": "needs-edit",
                "backend": "live",
            }
        ],
    )
    code = main(["stats", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "runs: 4" in listing
    assert "versions: 4" in listing
    assert "approval: approved 1, pending 1, rejected 1, needs-edit 1" in listing
    assert "briefs: coffee-wechat 2, sunscreen-xhs 1, zeta-brief 1" in listing
    assert "backends: unknown 3, live 1" in listing
    assert "channels: unknown 4" in listing
    assert "overall: count 0" in listing
    assert "min " not in listing
    assert "mean " not in listing
    assert "dimensions:" not in listing
    assert OFFLINE_SCORE_NOTE in listing


def _save_index(out: Path, name: str, brief_id: str, versions: list[dict]) -> None:
    directory = out / "runs" / name
    directory.mkdir(parents=True)
    _write_json(directory / "manifest.json", {"run_id": name, "brief_id": brief_id})
    _write_json(directory / "versions.json", {"run_id": name, "versions": versions})


def test_stats_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["stats", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "确认状态" in text
    assert "Brief" in text
    assert "离线分数" in text
    assert "渠道" in text

    code = main(["--help"])
    assert code == 0
    parent = capsys.readouterr().out
    assert "stats" in parent
    assert "确认状态" in parent
    assert "Brief" in parent
    assert "离线分数" in parent
    assert "渠道" in parent


def _mean(values: list[int | float]) -> float:
    return round(sum(values) / len(values), 2)


def _score_summary(values: list[int | float]) -> dict:
    if not values:
        return {"count": 0, "min": None, "max": None, "mean": None}
    return {
        "count": len(values),
        "min": min(values),
        "max": max(values),
        "mean": _mean(values),
    }


def _score_suffix(summary: dict) -> str:
    if summary["count"] == 0:
        return ""
    if summary["count"] == 1 or summary["min"] == summary["max"]:
        return f" mean {summary['mean']}"
    return f" min {summary['min']}, max {summary['max']}, mean {summary['mean']}"


def test_stats_text_rolls_up_different_group_scores(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "groups"
    _save_index(
        out,
        "sun-a",
        "sunscreen-xhs",
        [
            {
                "version": "v1",
                "created_at": "2024-01-01T00:00:00+00:00",
                "approval_status": "pending",
                "overall_score": 10,
                "backend": "mock",
                "channel": "xiaohongshu",
                "channel_label": "小红书",
            },
            {
                "version": "v2",
                "created_at": "2024-02-01T00:00:00+00:00",
                "approval_status": "approved",
                "overall_score": 90,
                "backend": "mock",
                "channel": "xiaohongshu",
                "channel_label": "小红书",
            },
        ],
    )
    _save_index(
        out,
        "sun-b",
        "sunscreen-xhs",
        [
            {
                "version": "v1",
                "created_at": "2024-01-02T00:00:00+00:00",
                "approval_status": "rejected",
                "overall_score": 1,
                "backend": "mock",
                "channel": "xiaohongshu",
                "channel_label": "小红书",
            },
            {
                "version": "v3",
                "created_at": "2024-03-01T00:00:00+00:00",
                "approval_status": "approved",
                "overall_score": 40,
                "backend": "mock",
                "channel": "xiaohongshu",
                "channel_label": "unknown",
            },
        ],
    )
    _save_index(
        out,
        "coffee-a",
        "coffee-wechat",
        [
            {
                "version": "v1",
                "created_at": "2024-04-01T00:00:00+00:00",
                "approval_status": "pending",
                "overall_score": 42,
                "backend": "mock",
                "channel": "wechat",
                "channel_label": "微信公众号",
            }
        ],
    )
    _save_index(
        out,
        "coffee-b",
        "coffee-wechat",
        [
            {
                "version": "v1",
                "created_at": "2024-04-02T00:00:00+00:00",
                "approval_status": "pending",
                "overall_score": 42,
                "backend": "mock",
                "channel": "wechat",
                "channel_label": "微信公众号",
            }
        ],
    )
    code = main(["stats", "--out", str(out)])
    assert code == 0
    listing = capsys.readouterr().out
    assert "runs: 4" in listing
    assert "versions: 6" in listing
    assert "approval: approved 2 min 40, max 90, mean 65.0, pending 2 mean 42.0" in listing
    assert (
        "briefs: coffee-wechat 2 mean 42.0, sunscreen-xhs 2 min 40, max 90, mean 65.0" in listing
    )
    assert "backends: mock 4 min 40, max 90, mean 53.5" in listing
    assert "channels: 微信公众号 2 mean 42.0, 小红书 2 min 40, max 90, mean 65.0" in listing
    assert "overall: count 4, min 40, max 90, mean 53.5" in listing
    assert OFFLINE_SCORE_NOTE in listing

    code = main(["stats", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    shared = {"count": 2, "min": 40, "max": 90, "mean": 65.0}
    sunscreen = next(row for row in payload["briefs"] if row["brief_id"] == "sunscreen-xhs")
    assert sunscreen["run_count"] == 2
    assert sunscreen["overall_scores"] == shared
    channel = next(row for row in payload["channels"] if row["channel"] == "xiaohongshu")
    assert channel["channel_label"] == "小红书"
    assert channel["overall_scores"] == shared
    assert payload["overall_scores"]["min"] == 40


def _assert_dimension_means(payload: dict, maps: list[dict]) -> None:
    assert list(payload["dimension_scores"]) == [key for key, _label in DIMENSIONS]
    for key, _label in DIMENSIONS:
        assert payload["dimension_scores"][key]["count"] == len(maps)
        assert payload["dimension_scores"][key]["mean"] == _mean([item[key] for item in maps])


def _paired_means(left: dict, right: dict) -> dict:
    return {
        key: {"mean": _mean([left["dimension_scores"][key], right["dimension_scores"][key]])}
        for key, _label in DIMENSIONS
    }


def _dimension_line(dimension_scores: dict) -> str:
    parts = [
        f"{label} {dimension_scores[key]['mean']}"
        for key, label in DIMENSIONS
        if key in dimension_scores
    ]
    return ", ".join(parts)


def test_score_drift_exits_one(briefs_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    assert main(
        ["run", str(briefs_dir / "fitness-douyin.yaml"), "--mock", "--run-id", "fit", "--out", str(out)]
    ) == 0
    capsys.readouterr()
    scores_path = out / "runs" / "fit" / "versions" / "v1" / "scores.json"
    payload = json.loads(scores_path.read_text(encoding="utf-8"))
    payload["drafts"][0]["score"]["overall"] = 1
    scores_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    code = main(["score", "--run", "fit", "--version", "v1", "--out", str(out)])
    assert code == 1
    assert "drift" in capsys.readouterr().err


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_failures_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["failures", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有未满分或被驳回的运行" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert captured.err == ""

    code = main(["failures", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["failures"] == []
    assert payload["skipped"] == []
    assert payload["kind"] == "offline_content_score"
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["failures", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有未满分或被驳回的运行" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err


def test_failures_text_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "low"
    (run / "versions" / "v1").mkdir(parents=True)
    _write_json(
        run / "manifest.json",
        {"run_id": "low", "brief_id": "coffee-wechat"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "low",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "approval_status": "pending",
                    "overall_score": 86,
                    "best_draft_id": "v1-a",
                    "dimension_scores": {
                        "selling_point_accuracy": 100,
                        "channel_fit": 100,
                        "compliance": 100,
                        "readability": 100,
                    },
                }
            ],
        },
    )
    _write_json(
        run / "versions" / "v1" / "checklist.json",
        {
            "items": [
                {
                    "draft_id": "v1-a",
                    "passed": False,
                    "summary": "",
                    "findings": [
                        {
                            "rule_id": "absolute_claim",
                            "severity": "high",
                            "message": "绝对化用语",
                            "evidence": "全网第一",
                            "suggestion": "",
                        }
                    ],
                }
            ]
        },
    )
    _write_json(
        run / "versions" / "v1" / "scores.json",
        {
            "kind": "offline_content_score",
            "not_business_conversion": True,
            "best_draft_id": "v1-a",
            "drafts": [
                {
                    "draft_id": "v1-a",
                    "variant": "A",
                    "score": {
                        "overall": 86,
                        "dimensions": {
                            "selling_point_accuracy": {"label": "WRONG", "score": 80},
                            "channel_fit": {"label": "WRONG", "score": 100},
                            "compliance": {"label": "WRONG", "score": 75},
                            "readability": {"label": "WRONG", "score": 100},
                        },
                    },
                },
                {
                    "draft_id": "v1-b",
                    "variant": "B",
                    "score": {"overall": 60, "dimensions": {}},
                },
            ],
        },
    )
    before = _snapshot(out)
    code = main(["failures", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    text = capsys.readouterr().out
    assert "low | coffee-wechat | v1 | approval pending | best v1-a | overall 86" in text
    assert "dimensions: 卖点准确 80, 合规 75" in text
    assert "checklist: failed" in text
    assert "high: absolute_claim | 绝对化用语 | 全网第一" in text
    assert "variants: B v1-b 60" in text
    assert "WRONG" not in text
    assert f"note: {OFFLINE_SCORE_NOTE}" in text

    code = main(["failures", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "offline_content_score"
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True
    assert payload["skipped"] == []
    assert len(payload["failures"]) == 1
    row = payload["failures"][0]
    assert row["run_id"] == "low"
    assert row["brief_id"] == "coffee-wechat"
    assert row["version"] == "v1"
    assert row["overall_score"] == 86
    assert row["weak_dimensions"][0]["label"] == "卖点准确"
    assert row["high_findings"][0]["evidence"] == "全网第一"
    assert row["variant_scores"][1]["overall"] == 60


def test_failures_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    run.mkdir(parents=True)
    _write_json(run / "manifest.json", {"run_id": "sun", "brief_id": "sunscreen-xhs"})
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "approval_status": "pending",
                    "overall_score": 100,
                    "best_draft_id": "v1-a",
                }
            ],
        },
    )
    code = main(["failures", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["failures", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["failures", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version" in capsys.readouterr().err


def test_failures_mock_run_is_omitted_and_does_not_call_a_model(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("failures must not call a model or rescore")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    before = _snapshot(out)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["failures", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "没有未满分或被驳回的运行" in captured.out
    assert "demo-sunscreen" not in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert captured.err == ""


def test_failures_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["failures", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text

    code = main(["--help"])
    assert code == 0
    assert "failures" in capsys.readouterr().out


def test_list_findings_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["list-findings", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有发现" in captured.out
    assert "runs: 0" in captured.out
    assert "with_findings: 0" in captured.out
    assert "without_findings: 0" in captured.out
    assert "listed: 0" in captured.out
    assert FINDINGS_INVENTORY_NOTE in captured.out
    assert captured.err == ""

    code = main(["list-findings", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["findings"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["kind"] == "stored_checklist_findings"
    assert payload["note"] == FINDINGS_INVENTORY_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["list-findings", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有发现" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err


def test_list_findings_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_finding_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        [
            {
                "draft_id": "z-b",
                "passed": False,
                "summary": "",
                "findings": [
                    {
                        "rule_id": "absolute_claim",
                        "severity": "high",
                        "message": "绝对化用语",
                        "evidence": "全网第一",
                        "suggestion": "删掉",
                    },
                    "skip",
                ],
            },
            {
                "draft_id": "z-a",
                "passed": True,
                "summary": "",
                "findings": [
                    {
                        "rule_id": "tone",
                        "severity": "medium",
                        "message": "语气偏硬",
                        "evidence": "",
                        "suggestion": "改语气",
                    }
                ],
            },
        ],
    )
    _write_finding_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [
            {"draft_id": "a-a", "passed": True, "summary": "", "findings": []},
            {
                "draft_id": "a-b",
                "passed": False,
                "summary": "",
                "findings": [{"rule_id": "tone", "severity": "medium"}],
            },
        ],
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["list-findings", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    assert "没有发现" not in text
    assert "zzz | coffee-wechat | v1 | z-b | absolute_claim | high | 全网第一" in text
    assert "zzz | coffee-wechat | v1 | z-a | tone | medium | —" in text
    assert "aaa | sunscreen-xhs | v1 | a-b | tone | medium | —" in text
    assert text.index("zzz |") < text.index("aaa |")
    assert "runs: 2" in text
    assert "with_findings: 2" in text
    assert "without_findings: 0" in text
    assert "listed: 3" in text
    assert "by_rule: tone 2, absolute_claim 1" in text
    assert "by_severity: medium 2, high 1" in text
    assert f"note: {FINDINGS_INVENTORY_NOTE}" in text

    code = main(["list-findings", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n_listed"] == 3
    assert payload["not_business_conversion"] is True
    assert payload["note"] == FINDINGS_INVENTORY_NOTE
    assert payload["skipped"] == ["nope"]
    row = payload["findings"][0]
    assert row["suggestion"] == "删掉"
    assert row["channel"] == "wechat"
    assert row["channel_label"] == "微信公众号"
    assert payload["findings"][2]["evidence"] is None
    assert payload["findings"][2]["draft_id"] == "a-b"
    assert payload["filters"]["rule"] is None

    code = main(["list-findings", "--rule", "tone", "--severity", "medium", "--channel", "xhs", "--out", str(out)])
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | a-b | tone | medium | —" in filtered
    assert "absolute_claim" not in filtered
    assert "zzz |" not in filtered
    assert "with_findings: 2" in filtered
    assert "listed: 1" in filtered

    code = main(
        ["list-findings", "--rule", "absolute_claim", "--severity", "medium", "--out", str(out)]
    )
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有发现" in empty
    assert "with_findings: 2" in empty
    assert "without_findings: 0" in empty
    assert "listed: 0" in empty
    assert "by_rule: —" in empty

    code = main(["list-findings", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert unknown["findings"] == []
    assert unknown["n_with_findings"] == 2
    assert unknown["n_listed"] == 0


def test_list_findings_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_finding_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [{"draft_id": "v1-a", "passed": True, "summary": "", "findings": []}],
    )
    code = main(["list-findings", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["list-findings", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["list-findings", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version" in capsys.readouterr().err


def test_list_findings_mock_run_has_no_rows_and_does_not_call_a_model(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-findings must not call a model or rescore")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    before = _snapshot(out)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["list-findings", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "没有发现" in captured.out
    assert "demo-sunscreen" not in captured.out
    assert FINDINGS_INVENTORY_NOTE in captured.out
    assert "with_findings: 0" in captured.out
    assert captured.err == ""


def test_list_findings_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["list-findings", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--rule" in text
    assert "--severity" in text
    assert "--channel" in text
    assert "--draft" in text
    assert "--brief" in text

    code = main(["--help"])
    assert code == 0
    assert "list-findings" in capsys.readouterr().out


def _write_finding_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str,
    channel_label: str,
    items: list[dict],
) -> None:
    run = out / "runs" / run_id
    (run / "versions" / "v1").mkdir(parents=True)
    _write_json(
        run / "manifest.json",
        {
            "run_id": run_id,
            "brief_id": brief_id,
            "channel": channel,
            "channel_label": channel_label,
        },
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": run_id,
            "versions": [
                {
                    "version": "v1",
                    "created_at": created_at,
                    "approval_status": "pending",
                    "overall_score": 100,
                    "best_draft_id": "recommended",
                    "channel": channel,
                    "channel_label": channel_label,
                }
            ],
        },
    )
    _write_json(run / "versions" / "v1" / "checklist.json", {"items": items})


_VALID_BRIEF = """\
id: ok-brief
title: 有效样例
locale: zh-CN
product:
  name: 示例产品
  category: 测试
  selling_points:
    - 卖点甲
    - 卖点乙
audience:
  segment: 测试人群
  tone: 平静
channel:
  name: 小红书
  format: note
  max_chars: 200
conversion:
  goal: 收藏
  cta: 评论告诉我
constraints:
  must_include:
    - 卖点甲
  forbidden_claims:
    - 医疗级
"""

_SHIPPED_IDS = [
    "coffee-wechat",
    "creditcard-official",
    "fitness-douyin",
    "kidsnack-ecommerce",
    "notebook-weibo",
    "sunscreen-xhs",
]

_SHIPPED_LABELS = {
    "coffee-wechat": "微信公众号",
    "creditcard-official": "官网",
    "fitness-douyin": "抖音",
    "kidsnack-ecommerce": "电商详情",
    "notebook-weibo": "微博",
    "sunscreen-xhs": "小红书",
}


def test_list_briefs_shipped(
    briefs_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-briefs must not call a model or score a draft")

    root = briefs_dir.parent
    monkeypatch.chdir(root)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    before = _snapshot(briefs_dir)
    mcw_dir = root / ".mcw"
    mcw_existed = mcw_dir.exists()
    before_mcw = _snapshot(mcw_dir) if mcw_existed else None

    code = main(["list-briefs"])
    assert code == 0
    captured = capsys.readouterr()
    listing = captured.out
    assert captured.err == ""
    assert "没有 Brief" not in listing
    assert "离线内容分" not in listing
    assert (
        "sunscreen-xhs | 夏季防晒乳小红书种草 | 小红书 | "
        "卖点 3 | 必含 1 | 禁称 2 | briefs/sunscreen-xhs.yaml"
    ) in listing
    for brief_id, label in _SHIPPED_LABELS.items():
        assert brief_id in listing
        assert label in listing
    assert "briefs: 6" in listing
    assert "channels: 抖音 1, 电商详情 1, 官网 1, 微信公众号 1, 微博 1, 小红书 1" in listing
    positions = [listing.index(brief_id) for brief_id in _SHIPPED_IDS]
    assert positions == sorted(positions)
    assert _snapshot(briefs_dir) == before
    if mcw_existed:
        assert _snapshot(mcw_dir) == before_mcw
    else:
        assert not mcw_dir.exists()

    code = main(["list-briefs", "--json"])
    assert code == 0
    raw = capsys.readouterr().out
    assert "小红书" in raw
    assert "\\u5c0f" not in raw
    payload = json.loads(raw)
    assert payload["directory"] == "briefs"
    assert payload["brief_count"] == 6
    assert payload["skipped"] == []
    assert [row["id"] for row in payload["briefs"]] == _SHIPPED_IDS
    assert "note" not in payload
    assert "not_business_conversion" not in payload
    by_id = {row["id"]: row for row in payload["briefs"]}
    for brief_id, label in _SHIPPED_LABELS.items():
        assert by_id[brief_id]["channel_label"] == label
        assert by_id[brief_id]["path"] == f"briefs/{Path(by_id[brief_id]['path']).name}"
    sun = by_id["sunscreen-xhs"]
    assert sun["path"] == "briefs/sunscreen-xhs.yaml"
    assert sun["title"] == "夏季防晒乳小红书种草"
    assert sun["locale"] == "zh-CN"
    assert sun["product_name"] == "澄光防晒乳 SPF50+"
    assert sun["category"] == "护肤"
    assert sun["audience_segment"] == "18-28 岁都市通勤族"
    assert sun["tone"] == "亲切、口语、不夸张"
    assert sun["channel"] == "xiaohongshu"
    assert sun["channel_format"] == "note"
    assert sun["max_chars"] == 450
    for key in (
        "selling_points",
        "must_include",
        "must_avoid",
        "forbidden_claims",
        "regulatory_notes",
        "disclaimers",
        "pain_points",
        "claims_allowed",
        "required_elements",
    ):
        assert isinstance(sun[key], int)
    assert sun["selling_points"] == 3
    assert sun["must_include"] == 1
    assert sun["must_avoid"] == 3
    assert sun["forbidden_claims"] == 2
    assert sun["regulatory_notes"] == 1
    assert sun["disclaimers"] == 1
    assert sun["pain_points"] == 1
    assert sun["claims_allowed"] == 3
    assert sun["required_elements"] == 3
    assert [(row["channel"], row["channel_label"], row["brief_count"]) for row in payload["channels"]] == [
        ("douyin", "抖音", 1),
        ("ecommerce", "电商详情", 1),
        ("official_site", "官网", 1),
        ("wechat", "微信公众号", 1),
        ("weibo", "微博", 1),
        ("xiaohongshu", "小红书", 1),
    ]


def test_list_briefs_filters(
    briefs_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(briefs_dir.parent)
    for channel in ("小红书", "xiaohongshu", "xhs"):
        code = main(["list-briefs", "--channel", channel])
        assert code == 0
        captured = capsys.readouterr()
        assert captured.err == ""
        assert "sunscreen-xhs | 夏季防晒乳小红书种草 | 小红书 |" in captured.out
        for other in (
            "coffee-wechat",
            "fitness-douyin",
            "creditcard-official",
            "kidsnack-ecommerce",
            "notebook-weibo",
        ):
            assert other not in captured.out
        assert "briefs: 1" in captured.out
        assert "channels: 小红书 1" in captured.out

    code = main(["list-briefs", "--id", "coffee-wechat"])
    assert code == 0
    listing = capsys.readouterr().out
    assert "coffee-wechat | 精品咖啡订阅公众号推文 | 微信公众号 |" in listing
    assert "sunscreen-xhs" not in listing
    assert "briefs: 1" in listing

    code = main(["list-briefs", "--channel", "抖音", "--id", "coffee-wechat"])
    assert code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "没有 Brief"
    assert "briefs:" not in captured.out
    assert captured.err == ""

    code = main(["list-briefs", "--channel", "抖音", "--id", "coffee-wechat", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["directory"] == "briefs"
    assert payload["briefs"] == []
    assert payload["skipped"] == []
    assert payload["brief_count"] == 0
    assert payload["channels"] == []


def test_list_briefs_missing_directory(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing-briefs"
    code = main(["list-briefs", str(missing)])
    assert code == 2
    assert f"找不到 Brief 目录: {missing}" in capsys.readouterr().err

    not_dir = tmp_path / "a-file.yaml"
    not_dir.write_text("id: x\n", encoding="utf-8")
    code = main(["list-briefs", str(not_dir)])
    assert code == 2
    assert f"找不到 Brief 目录: {not_dir}" in capsys.readouterr().err


def test_list_briefs_skips_invalid_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "inbox"
    folder.mkdir()
    (folder / "ok.yaml").write_text(_VALID_BRIEF, encoding="utf-8")
    (folder / "bad.yaml").write_text("id: [\n", encoding="utf-8")
    (folder / "notes.txt").write_text("ignore", encoding="utf-8")
    (folder / ".hidden.yaml").write_text("id: hidden\n", encoding="utf-8")
    nested = folder / "nested"
    nested.mkdir()
    (nested / "inside.yaml").write_text(_VALID_BRIEF, encoding="utf-8")
    before = _snapshot(folder)

    code = main(["list-briefs", str(folder)])
    assert code == 0
    captured = capsys.readouterr()
    expected = (Path(str(folder)) / "ok.yaml").as_posix()
    expected_bad = (Path(str(folder)) / "bad.yaml").as_posix()
    assert f"ok-brief | 有效样例 | 小红书 | 卖点 2 | 必含 1 | 禁称 1 | {expected}" in captured.out
    assert "briefs: 1" in captured.out
    assert "channels: 小红书 1" in captured.out
    assert "inside.yaml" not in captured.out
    assert "notes.txt" not in captured.out
    assert ".hidden.yaml" not in captured.out
    assert f"跳过无效 Brief 文件: {expected_bad}:" in captured.err
    assert "notes.txt" not in captured.err
    assert ".hidden.yaml" not in captured.err
    assert "inside.yaml" not in captured.err
    assert _snapshot(folder) == before
    assert not (tmp_path / ".mcw").exists()

    code = main(["list-briefs", str(folder), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    payload = json.loads(raw.out)
    assert payload["directory"] == str(folder)
    assert payload["brief_count"] == 1
    assert payload["briefs"][0]["id"] == "ok-brief"
    assert payload["briefs"][0]["selling_points"] == 2
    assert isinstance(payload["briefs"][0]["forbidden_claims"], int)
    assert payload["skipped"] == [
        {"path": expected_bad, "error": payload["skipped"][0]["error"]},
    ]
    assert payload["skipped"][0]["error"]
    assert "\n" not in payload["skipped"][0]["error"]


def test_list_briefs_empty_directory(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty = tmp_path / "empty-briefs"
    empty.mkdir()
    (empty / "notes.txt").write_text("not a brief", encoding="utf-8")
    (empty / "nested").mkdir()
    code = main(["list-briefs", str(empty)])
    assert code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "没有 Brief"
    assert "briefs:" not in captured.out
    assert captured.err == ""

    code = main(["list-briefs", str(empty), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["directory"] == str(empty)
    assert payload["briefs"] == []
    assert payload["skipped"] == []
    assert payload["brief_count"] == 0
    assert payload["channels"] == []


def test_list_briefs_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["list-briefs", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--json" in text
    assert "--channel" in text
    assert "--id" in text
    assert "briefs" in text

    code = main(["--help"])
    assert code == 0
    assert "list-briefs" in capsys.readouterr().out


def test_list_drafts_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["list-drafts", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有文案" in captured.out
    assert "runs: 0" in captured.out
    assert "with_drafts: 0" in captured.out
    assert "without_drafts: 0" in captured.out
    assert "listed: 0" in captured.out
    assert "recommended: 0" in captured.out
    assert "not_recommended: 0" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert captured.err == ""

    code = main(["list-drafts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["drafts"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["kind"] == "stored_drafts"
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["list-drafts", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有文案" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err


def test_list_drafts_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_draft_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        [
            "skip",
            None,
            {"id": "z-b", "variant": "B", "angle": "痛点", "char_count": 80},
            {"id": "z-a", "variant": "A", "angle": "清单", "char_count": 90},
            {"id": "z-c", "variant": "C", "angle": "", "char_count": 70},
        ],
        "z-a",
        scores=[
            {"draft_id": "z-b", "variant": "B", "angle": "痛点", "score": {"overall": 70}},
            {"draft_id": "z-a", "variant": "A", "angle": "清单", "score": {"overall": 100}},
        ],
        checklist_items=[
            {
                "draft_id": "z-b",
                "passed": False,
                "findings": [{"rule_id": "absolute_claim", "severity": "high"}, "skip"],
            },
            {"draft_id": "z-a", "passed": True, "findings": []},
        ],
    )
    _write_draft_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [
            {"id": "a-b", "variant": "B", "angle": "场景", "char_count": 40},
            {"id": "a-a", "variant": "A", "angle": "痛点", "char_count": 50},
        ],
        "a-a",
        scores=[
            {"draft_id": "a-b", "variant": "B", "angle": "场景", "score": {"overall": 88}},
            {"draft_id": "a-a", "variant": "A", "angle": "痛点", "score": {"overall": 100}},
        ],
        checklist_items=[
            {"draft_id": "a-b", "passed": False, "findings": [{"severity": "medium"}]},
            {"draft_id": "a-a", "passed": True, "findings": []},
        ],
    )
    _write_draft_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        [{"id": "bare-a", "variant": "A", "angle": "配料", "char_count": 12}],
        "bare-a",
        include_scores=False,
        include_checklist=False,
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["list-drafts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    assert "没有文案" not in text
    assert "skip" not in text
    assert "zzz | coffee-wechat | v1 | z-b | B | 痛点 | chars 80 | overall 70 | — | checklist failed | high 1" in text
    assert (
        "zzz | coffee-wechat | v1 | z-a | A | 清单 | chars 90 | overall 100 | recommended | checklist passed | high 0"
        in text
    )
    assert "zzz | coffee-wechat | v1 | z-c | C | — | chars 70 | overall — | — | checklist — | high —" in text
    assert (
        "aaa | sunscreen-xhs | v1 | a-b | B | 场景 | chars 40 | overall 88 | — | checklist failed | high 0"
        in text
    )
    assert (
        "aaa | sunscreen-xhs | v1 | a-a | A | 痛点 | chars 50 | overall 100 | recommended | checklist passed | high 0"
        in text
    )
    assert (
        "bare | kidsnack-ecommerce | v1 | bare-a | A | 配料 | chars 12 | overall — | recommended | checklist — | high —"
        in text
    )
    assert text.index("zzz |") < text.index("aaa |") < text.index("bare |")
    assert "runs: 3" in text
    assert "with_drafts: 3" in text
    assert "without_drafts: 0" in text
    assert "listed: 6" in text
    assert "recommended: 3" in text
    assert "not_recommended: 3" in text
    assert "by_brief: coffee-wechat 3, sunscreen-xhs 2, kidsnack-ecommerce 1" in text
    assert "by_channel: wechat 3, xiaohongshu 2, unknown 1" in text
    assert "by_variant: A 3, B 2, C 1" in text
    assert f"note: {OFFLINE_SCORE_NOTE}" in text

    code = main(["list-drafts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n_listed"] == 6
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["skipped"] == ["nope"]
    assert payload["drafts"][2]["angle"] == ""
    assert payload["drafts"][2]["overall"] is None
    assert payload["drafts"][2]["checklist_passed"] is None
    assert payload["drafts"][5]["channel"] == "unknown"
    assert payload["drafts"][5]["high_finding_count"] is None
    assert payload["filters"]["draft"] is None

    code = main(
        [
            "list-drafts",
            "--draft",
            "a-b",
            "--variant",
            "B",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | a-b | B | 场景 | chars 40 | overall 88 | — | checklist failed | high 0" in filtered
    assert "zzz |" not in filtered
    assert "bare |" not in filtered
    assert "with_drafts: 3" in filtered
    assert "listed: 1" in filtered
    assert "recommended: 0" in filtered
    assert "not_recommended: 1" in filtered

    code = main(["list-drafts", "--draft", "a-b", "--variant", "A", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有文案" in empty
    assert "with_drafts: 3" in empty
    assert "without_drafts: 0" in empty
    assert "listed: 0" in empty
    assert "by_brief: —" in empty

    code = main(["list-drafts", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["draft_id"] for row in unknown["drafts"]] == ["bare-a"]
    assert unknown["n_with_drafts"] == 3
    assert unknown["n_listed"] == 1


def test_list_drafts_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_draft_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [{"id": "v1-a", "variant": "A", "angle": "痛点", "char_count": 10}],
        "v1-a",
        include_scores=False,
        include_checklist=False,
    )
    code = main(["list-drafts", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["list-drafts", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["list-drafts", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["list-drafts", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_list_drafts_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, draft_id, overall in (("v1", "old-a", 11), ("v2", "new-a", 22)):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "drafts.json",
            {"drafts": [{"id": draft_id, "variant": "A", "angle": version, "char_count": 3}]},
        )
        _write_json(
            directory / "scores.json",
            {
                "drafts": [
                    {
                        "draft_id": draft_id,
                        "variant": "A",
                        "angle": version,
                        "score": {"overall": overall},
                    }
                ]
            },
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "best_draft_id": "old-a",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "best_draft_id": "new-a",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                },
            ],
        },
    )
    _write_json(run / "drafts.json", {"drafts": [{"id": "root-only", "variant": "A", "angle": "根", "char_count": 1}]})
    quiet = out / "runs" / "quiet"
    (quiet / "versions" / "v1").mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {
            "run_id": "quiet",
            "versions": [
                {"version": "v1", "created_at": "2024-03-01T00:00:00+00:00", "best_draft_id": "q-a"}
            ],
        },
    )

    code = main(["list-drafts", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "sun | sunscreen-xhs | v2 | new-a | A | v2 | chars 3 | overall 22 | recommended" in text
    assert "old-a" not in text
    assert "root-only" not in text
    assert "runs: 2" in text
    assert "with_drafts: 1" in text
    assert "without_drafts: 1" in text
    assert "listed: 1" in text

    code = main(["list-drafts", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["drafts"][0]["draft_id"] == "old-a"
    assert payload["drafts"][0]["version"] == "v1"
    assert payload["drafts"][0]["overall"] == 11
    assert payload["drafts"][0]["channel"] == "wechat"
    assert payload["drafts"][0]["recommended"] is True
    assert "new-a" not in json.dumps(payload["drafts"], ensure_ascii=False)


def test_list_drafts_mock_run_lists_every_draft_and_does_not_call_a_model(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-drafts must not call a model or rescore")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    root = out / "runs" / "demo-sunscreen" / "versions" / "v1"
    stored = json.loads((root / "drafts.json").read_text(encoding="utf-8"))
    scores = json.loads((root / "scores.json").read_text(encoding="utf-8"))
    checklist = json.loads((root / "checklist.json").read_text(encoding="utf-8"))
    assert len(stored["drafts"]) == 3
    before = _snapshot(out)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["list-drafts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有文案" not in text
    assert OFFLINE_SCORE_NOTE in text
    assert "listed: 3" in text
    assert "recommended: 1" in text
    assert "not_recommended: 2" in text
    best_id = scores["best_draft_id"]
    best_seen = False
    for draft in stored["drafts"]:
        assert draft["id"] in text
        line = next(line for line in text.splitlines() if draft["id"] in line)
        if draft["id"] == best_id:
            assert "recommended" in line
            best_seen = True
        else:
            assert "recommended" not in line
    assert best_seen
    assert len({item["draft_id"] for item in checklist["items"]}) == 3

    code = main(["list-drafts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert [row["draft_id"] for row in payload["drafts"]] == [item["id"] for item in stored["drafts"]]
    assert [row["variant"] for row in payload["drafts"]] == [item["variant"] for item in stored["drafts"]]
    assert [row["char_count"] for row in payload["drafts"]] == [item["char_count"] for item in stored["drafts"]]
    stored_overall = {item["draft_id"]: item["score"]["overall"] for item in scores["drafts"]}
    assert [row["overall"] for row in payload["drafts"]] == [
        stored_overall[item["id"]] for item in stored["drafts"]
    ]
    assert sum(1 for row in payload["drafts"] if row["recommended"]) == 1
    assert next(row["draft_id"] for row in payload["drafts"] if row["recommended"]) == best_id
    assert all(row["checklist_passed"] is True for row in payload["drafts"])
    assert all(row["high_finding_count"] == 0 for row in payload["drafts"])


def test_list_drafts_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["list-drafts", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--draft" in text
    assert "--variant" in text
    assert "--channel" in text
    assert "--brief" in text

    code = main(["--help"])
    assert code == 0
    assert "list-drafts" in capsys.readouterr().out


def test_show_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["show", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有文案" in captured.out
    assert "runs: 0" in captured.out
    assert "with_drafts: 0" in captured.out
    assert "without_drafts: 0" in captured.out
    assert "listed: 0" in captured.out
    assert "recommended: 0" in captured.out
    assert "not_recommended: 0" in captured.out
    assert OFFLINE_SCORE_NOTE in captured.out
    assert "```text" not in captured.out
    assert captured.err == ""

    code = main(["show", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["drafts"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["kind"] == "stored_draft_text"
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["show", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有文案" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err


def test_show_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_draft_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        [
            "skip",
            None,
            {"id": "z-b", "variant": "B", "angle": "痛点", "char_count": 80, "text": "痛点第一行\n痛点第二行"},
            {"id": "z-a", "variant": "A", "angle": "清单", "char_count": 90, "text": "清单正文"},
            {"id": "z-c", "variant": "C", "angle": "", "char_count": 70, "text": 12},
        ],
        "z-a",
        scores=[
            {
                "draft_id": "z-b",
                "variant": "B",
                "angle": "痛点",
                "score": {
                    "overall": 70,
                    "dimensions": {
                        "selling_point_accuracy": {"label": "卖点准确", "score": 80},
                        "channel_fit": {"label": "渠道适配", "score": 70},
                        "compliance": {"label": "合规", "score": 60},
                    },
                },
            },
            {
                "draft_id": "z-a",
                "variant": "A",
                "angle": "清单",
                "score": {
                    "overall": 100,
                    "dimensions": {
                        key: {"label": label, "score": 100} for key, label in DIMENSIONS
                    },
                },
            },
        ],
        checklist_items=[
            {
                "draft_id": "z-b",
                "passed": False,
                "findings": [
                    {
                        "rule_id": "absolute_claim",
                        "severity": "high",
                        "message": "绝对化用语",
                        "evidence": "全网第一",
                    },
                    "skip",
                    {"rule_id": "tone", "severity": "medium", "message": "语气偏硬", "evidence": "必须"},
                ],
            },
            {"draft_id": "z-a", "passed": True, "findings": []},
        ],
        record_extra={
            "approval_status": "approved",
            "reviewer": "提交人",
            "comment": "版本备注",
            "approval_reviewer": "林可",
            "approval_comment": "保留声明",
            "approved_draft_id": "z-a",
        },
        approval={"status": "rejected", "reviewer": "文件里的人", "comment": "文件里的话", "draft_id": "z-b"},
    )
    _write_draft_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [
            {"id": "a-b", "variant": "B", "angle": "场景", "char_count": 40, "text": "场景正文"},
            {"id": "a-a", "variant": "A", "angle": "痛点", "char_count": 50, "text": "痛点正文"},
        ],
        "a-a",
        scores=[
            {"draft_id": "a-b", "variant": "B", "angle": "场景", "score": {"overall": 88}},
            {"draft_id": "a-a", "variant": "A", "angle": "痛点", "score": {"overall": 100}},
        ],
        checklist_items=[
            {
                "draft_id": "a-b",
                "passed": False,
                "findings": [{"severity": "medium", "rule_id": "tone", "message": "语气", "evidence": "家人们"}],
            },
            {"draft_id": "a-a", "passed": True, "findings": []},
        ],
        approval={"status": "approved", "reviewer": "文件审阅", "comment": "文件意见", "draft_id": "a-a"},
    )
    _write_draft_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        [{"id": "bare-a", "variant": "A", "angle": "配料", "char_count": 12, "text": "配料表第一位是燕麦"}],
        "bare-a",
        include_scores=False,
        include_checklist=False,
        record_extra={"approval_status": None},
        approval={"status": "rejected", "reviewer": "周宁", "comment": "语气太满", "draft_id": "bare-a"},
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["list-drafts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    listing = capsys.readouterr().out
    assert "```text" not in listing
    assert "痛点第一行" not in listing
    assert "配料表第一位是燕麦" not in listing

    code = main(["show", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    lines = text.splitlines()
    assert "没有文案" not in text
    assert "文件里的人" not in text
    assert "版本备注" not in text
    assert text.index("zzz |") < text.index("aaa |") < text.index("bare |")
    z_b = _header_index(lines, "z-b")
    assert lines[z_b] == (
        "zzz | coffee-wechat | v1 | z-b | B | 痛点 | chars 80 | overall 70 | — | checklist failed | high 1"
    )
    assert lines[z_b + 1] == "dimensions: 卖点准确 80, 渠道适配 70, 合规 60, 可读性 —"
    assert lines[z_b + 2] == "```text"
    assert lines[z_b + 3] == "痛点第一行"
    assert lines[z_b + 4] == "痛点第二行"
    assert lines[z_b + 5] == "```"
    assert lines[z_b + 6] == "high: absolute_claim | 绝对化用语 | 全网第一"
    assert lines[z_b + 7] == "medium: tone | 语气偏硬 | 必须"
    z_a = _header_index(lines, "z-a")
    assert "recommended" in lines[z_a]
    assert lines[z_a + 1] == "dimensions: 卖点准确 100, 渠道适配 100, 合规 100, 可读性 100"
    assert lines[z_a + 2 : z_a + 5] == ["```text", "清单正文", "```"]
    z_c = _header_index(lines, "z-c")
    assert lines[z_c] == "zzz | coffee-wechat | v1 | z-c | C | — | chars 70 | overall — | — | checklist — | high —"
    assert lines[z_c + 1] == "text: —"
    assert lines[z_c + 2] == "approval: approved | reviewer 林可 | 保留声明 | draft z-a"
    a_b = _header_index(lines, "a-b")
    assert lines[a_b + 1] == "```text"
    assert lines[a_b + 2] == "场景正文"
    assert "medium: tone | 语气 | 家人们" in text
    bare = _header_index(lines, "bare-a")
    assert lines[bare].startswith(
        "bare | kidsnack-ecommerce | v1 | bare-a | A | 配料 | chars 12 | overall — | recommended | checklist — | high —"
    )
    assert lines[bare + 1] == "```text"
    assert lines[bare + 2] == "配料表第一位是燕麦"
    assert lines[bare + 3] == "```"
    assert lines[bare + 4] == "approval: rejected | reviewer 周宁 | 语气太满 | draft bare-a"
    assert text.count("approval:") == 3
    assert "runs: 3" in text
    assert "with_drafts: 3" in text
    assert "without_drafts: 0" in text
    assert "listed: 6" in text
    assert "recommended: 3" in text
    assert "not_recommended: 3" in text
    assert "by_brief: coffee-wechat 3, sunscreen-xhs 2, kidsnack-ecommerce 1" in text
    assert "by_channel: wechat 3, xiaohongshu 2, unknown 1" in text
    assert "by_variant: A 3, B 2, C 1" in text
    assert f"note: {OFFLINE_SCORE_NOTE}" in text

    code = main(["show", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_draft_text"
    assert payload["n_listed"] == 6
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["skipped"] == ["nope"]
    assert [row["text"] for row in payload["drafts"]] == [
        "痛点第一行\n痛点第二行",
        "清单正文",
        None,
        "场景正文",
        "痛点正文",
        "配料表第一位是燕麦",
    ]
    assert payload["drafts"][2]["dimensions"] is None
    assert payload["drafts"][2]["findings"] == []
    assert payload["drafts"][0]["dimensions"]["readability"] is None
    assert payload["drafts"][0]["dimensions"]["compliance"] == 60
    assert payload["drafts"][0]["findings"][1]["severity"] == "medium"
    assert payload["drafts"][0]["approval_status"] == "approved"
    assert payload["drafts"][0]["reviewer"] == "林可"
    assert payload["drafts"][3]["approval_status"] == "pending"
    assert payload["drafts"][3]["reviewer"] == "文件审阅"
    assert payload["drafts"][5]["channel"] == "unknown"
    assert payload["drafts"][5]["approval_status"] == "rejected"
    assert payload["filters"]["draft"] is None

    code = main(
        [
            "show",
            "--draft",
            "a-b",
            "--variant",
            "B",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "场景正文" in filtered
    assert "痛点第一行" not in filtered
    assert "配料表第一位是燕麦" not in filtered
    assert "zzz |" not in filtered
    assert "bare |" not in filtered
    assert "with_drafts: 3" in filtered
    assert "listed: 1" in filtered
    assert "recommended: 0" in filtered
    assert "not_recommended: 1" in filtered
    assert filtered.count("approval:") == 1

    code = main(["show", "--draft", "a-b", "--variant", "A", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有文案" in empty
    assert "```text" not in empty
    assert "with_drafts: 3" in empty
    assert "without_drafts: 0" in empty
    assert "listed: 0" in empty
    assert "by_brief: —" in empty

    code = main(["show", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["draft_id"] for row in unknown["drafts"]] == ["bare-a"]
    assert unknown["drafts"][0]["text"] == "配料表第一位是燕麦"
    assert unknown["n_with_drafts"] == 3
    assert unknown["n_listed"] == 1


def test_show_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_draft_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        [{"id": "v1-a", "variant": "A", "angle": "痛点", "char_count": 10, "text": "还在"}],
        "v1-a",
        include_scores=False,
        include_checklist=False,
    )
    code = main(["show", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["show", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["show", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["show", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_show_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, draft_id, overall, copy in (
        ("v1", "old-a", 11, "旧版正文"),
        ("v2", "new-a", 22, "新版第一行\n新版第二行"),
    ):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "drafts.json",
            {"drafts": [{"id": draft_id, "variant": "A", "angle": version, "char_count": 3, "text": copy}]},
        )
        _write_json(
            directory / "scores.json",
            {
                "drafts": [
                    {
                        "draft_id": draft_id,
                        "variant": "A",
                        "angle": version,
                        "score": {
                            "overall": overall,
                            "dimensions": {
                                "selling_point_accuracy": {"score": overall},
                                "channel_fit": {"score": overall},
                                "compliance": {"score": overall},
                                "readability": {"score": overall},
                            },
                        },
                    }
                ]
            },
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "best_draft_id": "old-a",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                    "approval_status": "pending",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "best_draft_id": "new-a",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                    "approval_status": "approved",
                    "approval_reviewer": "林可",
                    "approval_comment": "用新版",
                    "approved_draft_id": "new-a",
                },
            ],
        },
    )
    _write_json(
        run / "drafts.json",
        {"drafts": [{"id": "root-only", "variant": "A", "angle": "根", "char_count": 1, "text": "根目录正文"}]},
    )
    quiet = out / "runs" / "quiet"
    (quiet / "versions" / "v1").mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {
            "run_id": "quiet",
            "versions": [
                {"version": "v1", "created_at": "2024-03-01T00:00:00+00:00", "best_draft_id": "q-a"}
            ],
        },
    )

    code = main(["show", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "新版第一行" in text
    assert "新版第二行" in text
    assert "旧版正文" not in text
    assert "根目录正文" not in text
    assert "old-a" not in text
    assert "root-only" not in text
    assert "sun | sunscreen-xhs | v2 | new-a | A | v2 | chars 3 | overall 22 | recommended" in text
    assert "dimensions: 卖点准确 22, 渠道适配 22, 合规 22, 可读性 22" in text
    assert "approval: approved | reviewer 林可 | 用新版 | draft new-a" in text
    assert "runs: 2" in text
    assert "with_drafts: 1" in text
    assert "without_drafts: 1" in text
    assert "listed: 1" in text

    code = main(["show", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["drafts"][0]["draft_id"] == "old-a"
    assert payload["drafts"][0]["text"] == "旧版正文"
    assert payload["drafts"][0]["version"] == "v1"
    assert payload["drafts"][0]["overall"] == 11
    assert payload["drafts"][0]["channel"] == "wechat"
    assert payload["drafts"][0]["recommended"] is True
    assert payload["drafts"][0]["approval_status"] == "pending"
    assert "new-a" not in json.dumps(payload["drafts"], ensure_ascii=False)
    assert "根目录正文" not in json.dumps(payload["drafts"], ensure_ascii=False)


def test_show_mock_run_prints_stored_text_and_does_not_call_a_model(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("show must not call a model or rescore")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    root = out / "runs" / "demo-sunscreen" / "versions" / "v1"
    stored = json.loads((root / "drafts.json").read_text(encoding="utf-8"))
    scores = json.loads((root / "scores.json").read_text(encoding="utf-8"))
    checklist = json.loads((root / "checklist.json").read_text(encoding="utf-8"))
    history = json.loads((out / "runs" / "demo-sunscreen" / "versions.json").read_text(encoding="utf-8"))
    record = history["versions"][0]
    assert len(stored["drafts"]) == 3
    before = _snapshot(out)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["show", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    lines = text.splitlines()
    assert captured.err == ""
    assert "没有文案" not in text
    assert OFFLINE_SCORE_NOTE in text
    assert "listed: 3" in text
    assert "recommended: 1" in text
    assert "not_recommended: 2" in text
    assert text.count("approval:") == 1
    best_id = scores["best_draft_id"]
    best_seen = False
    score_by_id = {item["draft_id"]: item["score"] for item in scores["drafts"]}
    findings_by_id = {item["draft_id"]: item["findings"] for item in checklist["items"]}
    for draft in stored["drafts"]:
        assert draft["text"] in text
        header = next(
            line
            for line in lines
            if line.startswith("demo-sunscreen") and f"| {draft['id']} |" in line
        )
        if draft["id"] == best_id:
            assert "recommended" in header
            best_seen = True
        else:
            assert "recommended" not in header
        pos = lines.index(header)
        dims = score_by_id[draft["id"]]["dimensions"]
        expected_dims = "dimensions: " + ", ".join(
            f"{label} {dims[key]['score']}" for key, label in DIMENSIONS
        )
        assert lines[pos + 1] == expected_dims
        body = draft["text"].splitlines()
        assert lines[pos + 2] == "```text"
        assert lines[pos + 3 : pos + 3 + len(body)] == body
        assert lines[pos + 3 + len(body)] == "```"
    assert best_seen
    assert f"approval: {record['approval_status']} | {record['comment']}" in text

    code = main(["show", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_draft_text"
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert [row["draft_id"] for row in payload["drafts"]] == [item["id"] for item in stored["drafts"]]
    assert [row["text"] for row in payload["drafts"]] == [item["text"] for item in stored["drafts"]]
    assert [row["variant"] for row in payload["drafts"]] == [item["variant"] for item in stored["drafts"]]
    assert [row["char_count"] for row in payload["drafts"]] == [item["char_count"] for item in stored["drafts"]]
    assert [row["overall"] for row in payload["drafts"]] == [
        score_by_id[item["id"]]["overall"] for item in stored["drafts"]
    ]
    for row in payload["drafts"]:
        stored_dims = score_by_id[row["draft_id"]]["dimensions"]
        assert row["dimensions"] == {key: stored_dims[key]["score"] for key, _label in DIMENSIONS}
        assert row["findings"] == [
            {
                "rule_id": finding["rule_id"],
                "severity": finding["severity"],
                "message": finding["message"],
                "evidence": finding["evidence"],
                "suggestion": finding["suggestion"],
            }
            for finding in findings_by_id[row["draft_id"]]
        ]
        assert row["approval_status"] == record["approval_status"]
        assert row["comment"] == record["comment"]
    assert sum(1 for row in payload["drafts"] if row["recommended"]) == 1
    assert next(row["draft_id"] for row in payload["drafts"] if row["recommended"]) == best_id
    assert all(row["checklist_passed"] is True for row in payload["drafts"])
    assert all(row["high_finding_count"] == 0 for row in payload["drafts"])


def test_show_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["show", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--draft" in text
    assert "--variant" in text
    assert "--channel" in text
    assert "--brief" in text

    code = main(["--help"])
    assert code == 0
    assert "show" in capsys.readouterr().out


def _header_index(lines: list[str], draft_id: str) -> int:
    return next(index for index, line in enumerate(lines) if f"| {draft_id} |" in line)


def _write_draft_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    drafts: list,
    best_draft_id: str,
    *,
    scores: list | None = None,
    checklist_items: list | None = None,
    include_scores: bool = True,
    include_checklist: bool = True,
    record_extra: dict | None = None,
    approval: dict | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {
        "version": "v1",
        "created_at": created_at,
        "approval_status": "pending",
        "overall_score": 100,
        "best_draft_id": best_draft_id,
    }
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    if record_extra:
        record.update(record_extra)
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    _write_json(version_dir / "drafts.json", {"drafts": drafts})
    if include_scores:
        _write_json(version_dir / "scores.json", {"best_draft_id": best_draft_id, "drafts": scores or []})
    if include_checklist:
        _write_json(version_dir / "checklist.json", {"items": checklist_items or []})
    if approval is not None:
        _write_json(version_dir / "approval.json", approval)


def test_facts_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["facts", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有事实清单" in captured.out
    assert "facts runs=0 listed=0 with_facts=0 without_facts=0" in captured.out
    assert "by_brief: —" in captured.out
    assert "by_channel: —" in captured.out
    assert FACTS_INVENTORY_NOTE in captured.out
    assert "没有事实行" not in captured.out
    assert captured.err == ""

    code = main(["facts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["facts"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["kind"] == "stored_facts"
    assert payload["note"] == FACTS_INVENTORY_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["facts", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有事实清单" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err
    assert "facts runs=0 listed=0 with_facts=0 without_facts=0" in captured.out


def test_facts_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_fact_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        {
            "brief_id": "stored-coffee",
            "product_name": "冷萃咖啡",
            "extractor": "deterministic-v1",
            "max_chars": 800,
            "channel": "douyin",
            "selling_points": ["低酸", "冷萃 12 小时"],
            "must_include": ["低酸"],
            "must_avoid": ["治失眠"],
            "forbidden_claims": ["治疗"],
            "fact_lines": ["产品：冷萃咖啡", "卖点1：低酸", "必须出现：低酸"],
        },
    )
    _write_fact_run(
        out,
        "quiet",
        "creditcard-official",
        "2024-02-01T00:00:00+00:00",
        "official_site",
        "官网",
        None,
    )
    _write_fact_run(
        out,
        "bad",
        "bad-brief",
        "2024-03-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        None,
        raw_extracted="{",
    )
    _write_fact_run(
        out,
        "blank",
        "fitness-douyin",
        "2024-04-01T00:00:00+00:00",
        "douyin",
        "抖音",
        {},
    )
    _write_fact_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {
            "product_name": "澄光防晒乳",
            "extractor": "deterministic-v1",
            "selling_points": ["SPF50+"],
            "must_include": ["SPF50+", "声明"],
            "must_avoid": ["医疗"],
            "forbidden_claims": ["美白"],
            "fact_lines": ["产品：澄光防晒乳"],
            "max_chars": 500,
        },
    )
    _write_fact_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        {"product_name": "燕麦棒", "fact_lines": ["产品：燕麦棒"], "selling_points": ["燕麦"]},
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["facts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    lines = text.splitlines()
    assert "没有事实清单" not in text
    zzz = _header_index(lines, "stored-coffee")
    assert lines[zzz] == (
        "zzz | stored-coffee | v1 | 微信公众号 | 冷萃咖啡 | extractor deterministic-v1 | "
        "selling 2 | must_include 1 | must_avoid 1 | forbidden 1 | facts 3"
    )
    assert lines[zzz + 1 : zzz + 4] == ["产品：冷萃咖啡", "卖点1：低酸", "必须出现：低酸"]
    blank = _header_index(lines, "fitness-douyin")
    assert lines[blank] == (
        "blank | fitness-douyin | v1 | 抖音 | — | selling 0 | must_include 0 | must_avoid 0 | forbidden 0 | facts 0"
    )
    assert lines[blank + 1] == "没有事实行"
    aaa = _header_index(lines, "sunscreen-xhs")
    assert lines[aaa] == (
        "aaa | sunscreen-xhs | v1 | 小红书 | 澄光防晒乳 | extractor deterministic-v1 | "
        "selling 1 | must_include 2 | must_avoid 1 | forbidden 1 | facts 1"
    )
    assert lines[aaa + 1] == "产品：澄光防晒乳"
    bare = _header_index(lines, "kidsnack-ecommerce")
    assert lines[bare] == (
        "bare | kidsnack-ecommerce | v1 | unknown | 燕麦棒 | selling 1 | "
        "must_include 0 | must_avoid 0 | forbidden 0 | facts 1"
    )
    assert lines[bare + 1] == "产品：燕麦棒"
    assert text.index("zzz |") < text.index("blank |") < text.index("aaa |") < text.index("bare |")
    assert "quiet" not in text
    assert "bad-brief" not in text
    assert "bad |" not in text
    assert "facts runs=6 listed=4 with_facts=4 without_facts=2" in text
    assert "by_brief: fitness-douyin 1, kidsnack-ecommerce 1, stored-coffee 1, sunscreen-xhs 1" in text
    assert "by_channel: douyin 1, unknown 1, wechat 1, xiaohongshu 1" in text
    assert f"note: {FACTS_INVENTORY_NOTE}" in text
    assert "不是重新抽取" in text
    assert "转化率" in text

    code = main(["facts", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    payload = json.loads(raw.out)
    assert payload["n"] == 6
    assert payload["n_with_facts"] == 4
    assert payload["n_without_facts"] == 2
    assert payload["n_listed"] == 4
    assert payload["skipped"] == ["nope"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == FACTS_INVENTORY_NOTE
    assert payload["filters"]["run"] is None
    assert payload["filters"]["version"] is None
    assert payload["filters"]["channel"] is None
    assert payload["filters"]["brief"] is None
    assert [row["run_id"] for row in payload["facts"]] == ["zzz", "blank", "aaa", "bare"]
    assert payload["facts"][0]["brief_id"] == "stored-coffee"
    assert payload["facts"][0]["channel"] == "wechat"
    assert payload["facts"][0]["channel_label"] == "微信公众号"
    assert payload["facts"][0]["max_chars"] == 800
    assert payload["facts"][0]["fact_lines"] == ["产品：冷萃咖啡", "卖点1：低酸", "必须出现：低酸"]
    assert payload["facts"][1]["fact_lines"] == []
    assert payload["facts"][1]["product_name"] is None
    assert payload["facts"][3]["channel"] == "unknown"
    assert "douyin" not in json.dumps(payload["facts"][0], ensure_ascii=False)

    code = main(
        [
            "facts",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | 小红书 | 澄光防晒乳" in filtered
    assert "zzz |" not in filtered
    assert "blank |" not in filtered
    assert "bare |" not in filtered
    assert "facts runs=6 listed=1 with_facts=4 without_facts=2" in filtered

    code = main(["facts", "--brief", "sunscreen-xhs", "--channel", "wechat", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有事实清单" in empty
    assert "facts runs=6 listed=0 with_facts=4 without_facts=2" in empty
    assert "by_brief: —" in empty
    assert FACTS_INVENTORY_NOTE in empty

    code = main(["facts", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in unknown["facts"]] == ["bare"]
    assert unknown["n_with_facts"] == 4
    assert unknown["n_listed"] == 1
    assert unknown["facts"][0]["channel"] == "unknown"


def test_facts_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_fact_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {"product_name": "澄光防晒乳", "fact_lines": ["产品：澄光防晒乳"]},
    )
    code = main(["facts", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["facts", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["facts", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["facts", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_facts_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, product, line in (("v1", "旧咖啡", "旧事实"), ("v2", "新咖啡", "新事实")):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "extracted.json",
            {"product_name": product, "fact_lines": [line], "extractor": version},
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                },
            ],
        },
    )
    _write_json(run / "extracted.json", {"product_name": "根目录产品", "fact_lines": ["根目录事实"]})
    quiet = out / "runs" / "quiet"
    quiet.mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {
            "run_id": "quiet",
            "versions": [{"version": "v1", "created_at": "2024-03-01T00:00:00+00:00"}],
        },
    )

    code = main(["facts", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "sun | sunscreen-xhs | v2 | 小红书 | 新咖啡 | extractor v2 | selling 0 | must_include 0 | must_avoid 0 | forbidden 0 | facts 1" in text
    assert "新事实" in text
    assert "旧事实" not in text
    assert "根目录事实" not in text
    assert "facts runs=2 listed=1 with_facts=1 without_facts=1" in text

    code = main(["facts", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["facts"][0]["version"] == "v1"
    assert payload["facts"][0]["product_name"] == "旧咖啡"
    assert payload["facts"][0]["fact_lines"] == ["旧事实"]
    assert payload["facts"][0]["channel"] == "wechat"
    assert payload["facts"][0]["channel_label"] == "微信公众号"
    assert "新事实" not in json.dumps(payload["facts"], ensure_ascii=False)


def test_facts_mock_run_lists_stored_lines_and_does_not_call_extract(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("facts must not call a model, extract, or score")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    stored_path = out / "runs" / "demo-sunscreen" / "versions" / "v1" / "extracted.json"
    stored = json.loads(stored_path.read_text(encoding="utf-8"))
    assert stored["fact_lines"]
    before = _snapshot(out)
    extract_module = importlib.import_module("mcw.stages.extract")
    monkeypatch.setattr(extract_module, "extract", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.models.ExtractedFacts.from_dict", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["facts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有事实清单" not in text
    assert "没有事实行" not in text
    assert FACTS_INVENTORY_NOTE in text
    assert "不是重新抽取" in text
    assert "转化率" in text
    assert "facts runs=1 listed=1 with_facts=1 without_facts=0" in text
    header = (
        "demo-sunscreen | sunscreen-xhs | v1 | 小红书 | "
        f"{stored['product_name']} | extractor {stored['extractor']} | "
        f"selling {len(stored['selling_points'])} | "
        f"must_include {len(stored['must_include'])} | "
        f"must_avoid {len(stored['must_avoid'])} | "
        f"forbidden {len(stored['forbidden_claims'])} | "
        f"facts {len(stored['fact_lines'])}"
    )
    lines = text.splitlines()
    assert header in lines
    start = lines.index(header)
    assert lines[start + 1 : start + 1 + len(stored["fact_lines"])] == stored["fact_lines"]

    code = main(["facts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["not_business_conversion"] is True
    assert payload["note"] == FACTS_INVENTORY_NOTE
    assert payload["n_listed"] == 1
    row = payload["facts"][0]
    assert row["run_id"] == "demo-sunscreen"
    assert row["version"] == "v1"
    assert row["brief_id"] == stored["brief_id"]
    assert row["product_name"] == stored["product_name"]
    assert row["title"] == stored["title"]
    assert row["locale"] == stored["locale"]
    assert row["extractor"] == stored["extractor"]
    assert row["max_chars"] == stored["max_chars"]
    assert row["fact_lines"] == stored["fact_lines"]
    assert row["selling_points"] == stored["selling_points"]
    assert row["must_include"] == stored["must_include"]
    assert row["must_avoid"] == stored["must_avoid"]
    assert row["forbidden_claims"] == stored["forbidden_claims"]
    assert row["n_fact_lines"] == len(stored["fact_lines"])
    assert row["n_selling_points"] == len(stored["selling_points"])
    assert row["channel"] == "xiaohongshu"
    assert row["channel_label"] == "小红书"


def test_facts_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["facts", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--channel" in text
    assert "--brief" in text
    assert "只读" in text
    assert "不调用模型" in text
    assert "不是转化率" in text
    assert "不重新抽取" in text

    code = main(["--help"])
    assert code == 0
    assert "facts" in capsys.readouterr().out


def _write_fact_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    extracted: object | None,
    *,
    raw_extracted: str | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {
        "version": "v1",
        "created_at": created_at,
        "approval_status": "pending",
        "overall_score": 100,
    }
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    if raw_extracted is not None:
        (version_dir / "extracted.json").write_text(raw_extracted, encoding="utf-8")
    elif extracted is not None:
        _write_json(version_dir / "extracted.json", extracted)


def test_scores_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["scores", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有分数" in captured.out
    assert "scores runs=0 listed=0 with_scores=0 without_scores=0" in captured.out
    assert "by_brief: —" in captured.out
    assert "by_channel: —" in captured.out
    assert "by_variant: —" in captured.out
    assert f"note: {OFFLINE_SCORE_NOTE}" in captured.out
    assert "转化率" in captured.out
    assert captured.err == ""

    code = main(["scores", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr().out
    assert "离线内容分" in raw
    payload = json.loads(raw)
    assert payload["scores"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["kind"] == "stored_scores"
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["scores", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有分数" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err
    assert "scores runs=0 listed=0 with_scores=0 without_scores=0" in captured.out
    assert f"note: {OFFLINE_SCORE_NOTE}" in captured.out


def test_scores_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_score_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        {
            "best_draft_id": "z-b",
            "drafts": [
                "skip",
                _score_entry("z-b", "B", "痛点", 99, {key: 10 for key, _label in DIMENSIONS}),
                _score_entry("z-a", "A", "清单", 100, {key: 100 for key, _label in DIMENSIONS}),
            ],
        },
        best_draft_id="z-a",
    )
    _write_score_run(
        out,
        "quiet",
        "creditcard-official",
        "2024-02-01T00:00:00+00:00",
        "official_site",
        "官网",
        None,
    )
    _write_score_run(
        out,
        "bad",
        "bad-brief",
        "2024-03-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        None,
        raw_scores="{",
    )
    _write_score_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {
            "drafts": [
                _score_entry(
                    "a-b",
                    "B",
                    "场景",
                    88,
                    {
                        "selling_point_accuracy": 7,
                        "channel_fit": 80,
                        "compliance": 90,
                        "readability": 70,
                    },
                ),
                _score_entry("a-a", "A", "痛点", 100, {key: 100 for key, _label in DIMENSIONS}),
            ]
        },
        best_draft_id="a-a",
    )
    _write_score_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        {"drafts": [_score_entry("bare-a", "A", "简", 50, {key: 40 for key, _label in DIMENSIONS})]},
        best_draft_id="bare-a",
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["scores", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    assert "没有分数" not in text
    assert (
        "zzz | coffee-wechat | v1 | z-b | B | 痛点 | "
        "卖点准确 10 | 渠道适配 10 | 合规 10 | 可读性 10 | overall 99 | —"
    ) in text
    assert (
        "zzz | coffee-wechat | v1 | z-a | A | 清单 | "
        "卖点准确 100 | 渠道适配 100 | 合规 100 | 可读性 100 | overall 100 | recommended"
    ) in text
    assert (
        "aaa | sunscreen-xhs | v1 | a-b | B | 场景 | "
        "卖点准确 7 | 渠道适配 80 | 合规 90 | 可读性 70 | overall 88 | —"
    ) in text
    assert (
        "aaa | sunscreen-xhs | v1 | a-a | A | 痛点 | "
        "卖点准确 100 | 渠道适配 100 | 合规 100 | 可读性 100 | overall 100 | recommended"
    ) in text
    assert (
        "bare | kidsnack-ecommerce | v1 | bare-a | A | 简 | "
        "卖点准确 40 | 渠道适配 40 | 合规 40 | 可读性 40 | overall 50 | recommended"
    ) in text
    assert text.index("zzz |") < text.index("aaa |") < text.index("bare |")
    assert "quiet" not in text
    assert "bad-brief" not in text
    assert "bad |" not in text
    assert "scores runs=5 listed=5 with_scores=3 without_scores=2" in text
    assert "by_brief: coffee-wechat 2, sunscreen-xhs 2, kidsnack-ecommerce 1" in text
    assert "by_channel: wechat 2, xiaohongshu 2, unknown 1" in text
    assert "by_variant: A 3, B 2" in text
    assert f"note: {OFFLINE_SCORE_NOTE}" in text
    assert "转化率" in text

    code = main(["scores", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    assert "离线内容分" in raw.out
    payload = json.loads(raw.out)
    assert payload["kind"] == "stored_scores"
    assert payload["n"] == 5
    assert payload["n_with_scores"] == 3
    assert payload["n_without_scores"] == 2
    assert payload["n_listed"] == 5
    assert payload["n_recommended"] == 3
    assert payload["skipped"] == ["nope"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["filters"]["run"] is None
    assert payload["filters"]["version"] is None
    assert [row["draft_id"] for row in payload["scores"]] == ["z-b", "z-a", "a-b", "a-a", "bare-a"]
    assert payload["scores"][0]["overall"] == 99
    assert payload["scores"][0]["selling_point_accuracy"] == 10
    assert payload["scores"][0]["recommended"] is False
    assert payload["scores"][2]["selling_point_accuracy"] == 7
    assert payload["scores"][2]["overall"] == 88
    assert payload["scores"][4]["channel"] == "unknown"

    code = main(
        [
            "scores",
            "--draft",
            "a-b",
            "--variant",
            "B",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | a-b | B | 场景 | 卖点准确 7 |" in filtered
    assert "zzz |" not in filtered
    assert "bare |" not in filtered
    assert "scores runs=5 listed=1 with_scores=3 without_scores=2" in filtered
    assert f"note: {OFFLINE_SCORE_NOTE}" in filtered

    code = main(["scores", "--draft", "a-b", "--variant", "A", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有分数" in empty
    assert "scores runs=5 listed=0 with_scores=3 without_scores=2" in empty
    assert "by_brief: —" in empty
    assert "by_variant: —" in empty
    assert f"note: {OFFLINE_SCORE_NOTE}" in empty

    code = main(["scores", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["draft_id"] for row in unknown["scores"]] == ["bare-a"]
    assert unknown["n_with_scores"] == 3
    assert unknown["n_listed"] == 1
    assert unknown["scores"][0]["channel"] == "unknown"


def test_scores_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_score_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {"drafts": [_score_entry("s-a", "A", "痛点", 100, {key: 100 for key, _label in DIMENSIONS})]},
        best_draft_id="s-a",
    )
    code = main(["scores", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["scores", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["scores", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["scores", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_scores_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, draft_id, overall in (("v1", "old-a", 11), ("v2", "new-a", 100)):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "scores.json",
            {"drafts": [_score_entry(draft_id, "A", version, overall, {key: overall for key, _label in DIMENSIONS})]},
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "best_draft_id": "old-a",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "best_draft_id": "new-a",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                },
            ],
        },
    )
    _write_json(
        run / "scores.json",
        {"drafts": [_score_entry("root-only", "A", "根目录", 1, {key: 1 for key, _label in DIMENSIONS})]},
    )
    quiet = out / "runs" / "quiet"
    quiet.mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {"run_id": "quiet", "versions": [{"version": "v1", "created_at": "2024-03-01T00:00:00+00:00"}]},
    )

    code = main(["scores", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "sun | sunscreen-xhs | v2 | new-a | A | v2 | 卖点准确 100 | 渠道适配 100 | 合规 100 | 可读性 100 | overall 100 | recommended" in text
    assert "old-a" not in text
    assert "根目录" not in text
    assert "scores runs=2 listed=1 with_scores=1 without_scores=1" in text
    assert f"note: {OFFLINE_SCORE_NOTE}" in text

    code = main(["scores", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["scores"][0]["version"] == "v1"
    assert payload["scores"][0]["draft_id"] == "old-a"
    assert payload["scores"][0]["overall"] == 11
    assert payload["scores"][0]["channel"] == "wechat"
    assert payload["scores"][0]["channel_label"] == "微信公众号"
    assert payload["scores"][0]["recommended"] is True
    assert "new-a" not in json.dumps(payload["scores"], ensure_ascii=False)


def test_scores_mock_run_prints_tampered_stored_scores(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("scores must not call a model, load a brief, or rescore")

    out = tmp_path / "out"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    scores_path = out / "runs" / "demo-sunscreen" / "versions" / "v1" / "scores.json"
    stored = json.loads(scores_path.read_text(encoding="utf-8"))
    assert len(stored["drafts"]) > 1
    target = stored["drafts"][0]
    target["score"]["dimensions"]["selling_point_accuracy"]["score"] = 7
    target["score"]["overall"] = 13
    scores_path.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    before = _snapshot(out)
    extract_module = importlib.import_module("mcw.stages.extract")
    monkeypatch.setattr(extract_module, "extract", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.models.ExtractedFacts.from_dict", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.cli.score_text", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["scores", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有分数" not in text
    assert OFFLINE_SCORE_NOTE in text
    assert "转化率" in text
    assert f"scores runs=1 listed={len(stored['drafts'])} with_scores=1 without_scores=0" in text
    tampered = (
        f"demo-sunscreen | sunscreen-xhs | v1 | {target['draft_id']} | {target['variant']} | {target['angle']} | "
        "卖点准确 7 | 渠道适配 "
        f"{target['score']['dimensions']['channel_fit']['score']} | 合规 "
        f"{target['score']['dimensions']['compliance']['score']} | 可读性 "
        f"{target['score']['dimensions']['readability']['score']} | overall 13 | "
    )
    assert tampered in text
    for row in stored["drafts"]:
        assert row["draft_id"] in text
    best_id = stored["best_draft_id"]
    best_line = next(line for line in text.splitlines() if best_id in line and line.startswith("demo-sunscreen"))
    if best_id == target["draft_id"]:
        assert best_line.endswith("recommended")
        assert "overall 13" in best_line
    else:
        assert best_line.endswith("recommended")
        assert "overall 13" not in best_line

    code = main(["scores", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_scores"
    assert payload["not_business_conversion"] is True
    assert payload["note"] == OFFLINE_SCORE_NOTE
    assert payload["n_listed"] == len(stored["drafts"])
    assert [row["draft_id"] for row in payload["scores"]] == [item["draft_id"] for item in stored["drafts"]]
    first = payload["scores"][0]
    assert first["selling_point_accuracy"] == 7
    assert first["overall"] == 13
    assert first["channel_fit"] == target["score"]["dimensions"]["channel_fit"]["score"]
    assert first["recommended"] is (first["draft_id"] == best_id)
    assert sum(1 for row in payload["scores"] if row["recommended"]) == 1


def test_scores_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["scores", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--draft" in text
    assert "--variant" in text
    assert "--channel" in text
    assert "--brief" in text
    assert "只读" in text
    assert "不重算量表" in text
    assert "不是转化率" in text

    code = main(["--help"])
    assert code == 0
    assert "scores" in capsys.readouterr().out


def _score_entry(
    draft_id: str,
    variant: str,
    angle: str,
    overall: object,
    dimensions: dict[str, object],
) -> dict:
    return {
        "draft_id": draft_id,
        "variant": variant,
        "angle": angle,
        "score": {
            "overall": overall,
            "dimensions": {
                key: {"label": label, "score": dimensions[key]}
                for key, label in DIMENSIONS
                if key in dimensions
            },
        },
    }


def _write_score_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    scores: object | None,
    *,
    raw_scores: str | None = None,
    best_draft_id: str | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {
        "version": "v1",
        "created_at": created_at,
        "approval_status": "pending",
        "overall_score": 100,
    }
    if best_draft_id is not None:
        record["best_draft_id"] = best_draft_id
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    if raw_scores is not None:
        (version_dir / "scores.json").write_text(raw_scores, encoding="utf-8")
    elif scores is not None:
        _write_json(version_dir / "scores.json", scores)


def test_approvals_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["approvals", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有确认" in captured.out
    assert "approvals runs=0 listed=0 pending=0 approved=0 rejected=0 other=0" in captured.out
    assert "by_brief: —" in captured.out
    assert "by_status: —" in captured.out
    assert "by_channel: —" in captured.out
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in captured.out
    assert "转化率" in captured.out
    assert "发布闸门" in captured.out
    assert captured.err == ""

    code = main(["approvals", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr().out
    assert "审阅记录" in raw
    payload = json.loads(raw)
    assert payload["approvals"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["n_pending"] == 0
    assert payload["n_approved"] == 0
    assert payload["n_rejected"] == 0
    assert payload["n_other"] == 0
    assert payload["kind"] == "stored_approvals"
    assert payload["note"] == APPROVALS_INVENTORY_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["approvals", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有确认" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err
    assert "approvals runs=0 listed=0 pending=0 approved=0 rejected=0 other=0" in captured.out
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in captured.out


def test_approvals_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["approvals", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--status" in text
    assert "--reviewer" in text
    assert "--draft" in text
    assert "--channel" in text
    assert "--brief" in text
    assert "只读" in text
    assert "不改写确认" in text
    assert "不调用模型" in text
    assert "pending" in text

    code = main(["--help"])
    assert code == 0
    assert "approvals" in capsys.readouterr().out


def test_approvals_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_approval_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {"approval_status": "pending"},
        {"status": "pending", "reviewer": None, "comment": None, "draft_id": None, "decided_at": None, "source": "stub"},
    )
    code = main(["approvals", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["approvals", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["approvals", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["approvals", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_approvals_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_approval_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        {"approval_status": "pending"},
        {
            "status": "pending",
            "reviewer": None,
            "comment": None,
            "draft_id": None,
            "decided_at": None,
            "source": "stub",
        },
    )
    _write_approval_run(
        out,
        "rej",
        "creditcard-official",
        "2024-02-01T00:00:00+00:00",
        "official_site",
        "官网",
        {
            "approval_status": "rejected",
            "approval_reviewer": "周宁",
            "reviewer": "提交人",
            "approval_comment": "语气太满",
            "comment": "版本备注",
            "approved_draft_id": "r-a",
        },
        {
            "status": "approved",
            "reviewer": "文件审阅",
            "comment": "文件里的话",
            "draft_id": "file-draft",
            "decided_at": "2024-02-02T00:00:00+00:00",
            "source": "examples/approval-rejected.json",
        },
    )
    _write_approval_run(
        out,
        "bad",
        "coffee-wechat",
        "2024-03-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        {"approval_status": "pending"},
        raw_approval="{",
    )
    _write_approval_run(
        out,
        "blank",
        "fitness-douyin",
        "2024-04-01T00:00:00+00:00",
        "douyin",
        "抖音",
        {
            "approval_status": "approved",
            "reviewer": "提交人",
            "approval_reviewer": "",
            "comment": "版本备注",
            "approval_comment": "",
            "approved_draft_id": "",
            "draft_id": "index-draft",
            "decided_at": "",
        },
        {
            "status": "rejected",
            "reviewer": "林可",
            "comment": "文件里的话 带空格",
            "draft_id": "file-draft",
            "decided_at": "2024-04-02T00:00:00+00:00",
            "source": "hand.json",
        },
    )
    _write_approval_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {
            "approval_status": "approved",
            "reviewer": "提交人",
            "approval_reviewer": "林可",
            "comment": "版本备注",
            "approval_comment": "索引意见 带空格",
            "approved_draft_id": "a-a",
        },
        {
            "status": "approved",
            "reviewer": "文件审阅",
            "comment": "卖点没有越出事实清单，声明还在，可以发布。",
            "draft_id": "A",
            "decided_at": "2024-05-02T00:00:00+00:00",
            "source": "examples/approval-approved.json",
        },
    )
    _write_approval_run(
        out,
        "indexonly",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        {
            "approval_status": "needs-edit",
            "reviewer": "索引人",
            "comment": "只在索引",
            "approved_draft_id": "i-a",
        },
    )
    (out / "runs" / "nope").mkdir(parents=True)
    (out / "runs" / "zzz" / "versions" / "v1" / "drafts.json").write_text(
        json.dumps({"drafts": [{"id": "z-a", "text": "咖啡正文不该出现"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    before = _snapshot(out)
    code = main(["approvals", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    assert "没有确认" not in text
    assert "咖啡正文不该出现" not in text
    assert "卖点准确" not in text
    assert (
        "zzz | coffee-wechat | v1 | 微信公众号 | pending | — | draft — | decided — | stub | —"
    ) in text
    assert (
        "rej | creditcard-official | v1 | 官网 | rejected | 周宁 | draft r-a | "
        "decided 2024-02-02T00:00:00+00:00 | examples/approval-rejected.json | 语气太满"
    ) in text
    assert (
        "bad | coffee-wechat | v1 | 微信公众号 | pending | — | draft — | decided — | — | —"
    ) in text
    assert (
        "blank | fitness-douyin | v1 | 抖音 | approved | — | draft — | decided — | hand.json | —"
    ) in text
    assert (
        "aaa | sunscreen-xhs | v1 | 小红书 | approved | 林可 | draft a-a | "
        "decided 2024-05-02T00:00:00+00:00 | examples/approval-approved.json | 索引意见 带空格"
    ) in text
    assert (
        "indexonly | kidsnack-ecommerce | v1 | unknown | needs-edit | 索引人 | draft i-a | decided — | — | 只在索引"
    ) in text
    assert text.index("zzz |") < text.index("rej |") < text.index("bad |")
    assert text.index("bad |") < text.index("blank |") < text.index("aaa |") < text.index("indexonly |")
    assert "文件审阅" not in text
    assert "文件里的话" not in text
    assert "提交人" not in text
    assert "版本备注" not in text
    assert "file-draft" not in text
    assert "2024-04-02" not in text
    assert "approvals runs=6 listed=6 pending=2 approved=2 rejected=1 other=1" in text
    assert "by_brief: coffee-wechat 2, creditcard-official 1, fitness-douyin 1, kidsnack-ecommerce 1, sunscreen-xhs 1" in text
    assert "by_status: approved 2, pending 2, needs-edit 1, rejected 1" in text
    assert "by_channel: wechat 2, douyin 1, official_site 1, unknown 1, xiaohongshu 1" in text
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in text
    assert "转化率" in text
    assert "发布闸门" in text

    code = main(["approvals", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    assert "审阅记录" in raw.out
    payload = json.loads(raw.out)
    assert payload["kind"] == "stored_approvals"
    assert payload["n"] == 6
    assert payload["n_listed"] == 6
    assert payload["n_pending"] == 2
    assert payload["n_approved"] == 2
    assert payload["n_rejected"] == 1
    assert payload["n_other"] == 1
    assert payload["skipped"] == ["nope"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == APPROVALS_INVENTORY_NOTE
    assert payload["filters"]["run"] is None
    assert payload["filters"]["version"] is None
    assert payload["filters"]["status"] is None
    assert [row["run_id"] for row in payload["approvals"]] == [
        "zzz",
        "rej",
        "bad",
        "blank",
        "aaa",
        "indexonly",
    ]
    blank = payload["approvals"][3]
    assert blank["reviewer"] == ""
    assert blank["comment"] == ""
    assert blank["approved_draft_id"] == ""
    assert blank["decided_at"] == ""
    assert blank["approval_status"] == "approved"
    assert blank["approval_source"] == "hand.json"
    approved = payload["approvals"][4]
    assert approved["reviewer"] == "林可"
    assert approved["comment"] == "索引意见 带空格"
    assert approved["approved_draft_id"] == "a-a"
    assert approved["approval_source"] == "examples/approval-approved.json"
    assert approved["decided_at"] == "2024-05-02T00:00:00+00:00"
    assert "overall" not in approved
    assert "text" not in approved
    assert "selling_point_accuracy" not in approved
    unread = payload["approvals"][2]
    assert unread["approval_status"] == "pending"
    assert unread["approval_source"] is None
    assert unread["decided_at"] is None
    missing = payload["approvals"][5]
    assert missing["approval_status"] == "needs-edit"
    assert missing["channel"] == "unknown"
    assert missing["approval_source"] is None
    assert missing["decided_at"] is None

    code = main(
        [
            "approvals",
            "--status",
            "approved",
            "--reviewer",
            "林可",
            "--draft",
            "a-a",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | 小红书 | approved | 林可 | draft a-a |" in filtered
    assert "zzz |" not in filtered
    assert "blank |" not in filtered
    assert "indexonly |" not in filtered
    assert "approvals runs=6 listed=1 pending=0 approved=1 rejected=0 other=0" in filtered
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in filtered

    code = main(["approvals", "--status", "approved", "--reviewer", "林可", "--draft", "missing", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有确认" in empty
    assert "approvals runs=6 listed=0 pending=0 approved=0 rejected=0 other=0" in empty
    assert "by_brief: —" in empty
    assert "by_status: —" in empty
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in empty

    code = main(["approvals", "--status", "needs-edit", "--out", str(out), "--json"])
    assert code == 0
    odd = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in odd["approvals"]] == ["indexonly"]
    assert odd["n"] == 6
    assert odd["n_listed"] == 1
    assert odd["n_other"] == 1
    assert odd["n_pending"] == 0

    code = main(["approvals", "--status", "not-a-real-status", "--out", str(out)])
    assert code == 0
    unknown_status = capsys.readouterr().out
    assert "没有确认" in unknown_status
    assert "approvals runs=6 listed=0 pending=0 approved=0 rejected=0 other=0" in unknown_status

    code = main(["approvals", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in unknown["approvals"]] == ["indexonly"]
    assert unknown["n"] == 6
    assert unknown["n_listed"] == 1
    assert unknown["approvals"][0]["channel"] == "unknown"


def test_approvals_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, reviewer, status in (("v1", "旧审阅", "pending"), ("v2", "林可", "approved")):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "approval.json",
            {
                "status": status,
                "reviewer": reviewer,
                "comment": version,
                "draft_id": "old-a" if version == "v1" else "new-a",
                "decided_at": None if version == "v1" else "2024-02-02T00:00:00+00:00",
                "source": "stub" if version == "v1" else "examples/approval-approved.json",
            },
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "approval_status": "pending",
                    "approval_reviewer": "旧审阅",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "approval_status": "approved",
                    "approval_reviewer": "林可",
                    "approval_comment": "可以发布",
                    "approved_draft_id": "new-a",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                },
            ],
        },
    )
    _write_json(
        run / "approval.json",
        {
            "status": "rejected",
            "reviewer": "根目录",
            "comment": "根目录不该出现",
            "draft_id": "root-only",
            "decided_at": "1999-01-01T00:00:00+00:00",
            "source": "root-approval.json",
        },
    )
    quiet = out / "runs" / "quiet"
    quiet.mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {
            "run_id": "quiet",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-03-01T00:00:00+00:00",
                    "approval_status": "pending",
                }
            ],
        },
    )
    _write_json(
        quiet / "approval.json",
        {
            "status": "approved",
            "reviewer": "根目录",
            "comment": "根目录不该出现",
            "draft_id": "root-only",
            "decided_at": "1999-01-01T00:00:00+00:00",
            "source": "root-approval.json",
        },
    )

    code = main(["approvals", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert (
        "sun | sunscreen-xhs | v2 | 小红书 | approved | 林可 | draft new-a | "
        "decided 2024-02-02T00:00:00+00:00 | examples/approval-approved.json | 可以发布"
    ) in text
    assert "old-a" not in text
    assert "旧审阅" not in text
    assert "根目录不该出现" not in text
    assert "root-only" not in text
    assert "root-approval.json" not in text
    assert "quiet | coffee-wechat | v1 | unknown | pending | — | draft — | decided — | — | —" in text
    assert "approvals runs=2 listed=2 pending=1 approved=1 rejected=0 other=0" in text
    assert f"note: {APPROVALS_INVENTORY_NOTE}" in text

    code = main(["approvals", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["n_listed"] == 1
    row = payload["approvals"][0]
    assert row["version"] == "v1"
    assert row["approval_status"] == "pending"
    assert row["reviewer"] == "旧审阅"
    assert row["approved_draft_id"] == "old-a"
    assert row["approval_source"] == "stub"
    assert row["decided_at"] is None
    assert row["channel"] == "wechat"
    assert row["channel_label"] == "微信公众号"
    assert "new-a" not in json.dumps(payload["approvals"], ensure_ascii=False)
    assert "根目录" not in json.dumps(payload["approvals"], ensure_ascii=False)


def test_approvals_mock_run_lists_stored_approval_and_does_not_call_a_model(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("approvals must not call a model, load a brief, or rewrite confirmation")

    out = tmp_path / "out"
    approval = Path(__file__).parents[1] / "examples" / "approval-approved.json"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--continue-run",
                "demo-sunscreen",
                "--reviewer",
                "提交人",
                "--comment",
                "版本备注",
                "--approval",
                str(approval),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    version_dir = out / "runs" / "demo-sunscreen" / "versions" / "v2"
    approval_path = version_dir / "approval.json"
    stored = json.loads(approval_path.read_text(encoding="utf-8"))
    assert stored["status"] == "approved"
    assert stored["reviewer"] == "林可"
    assert stored["draft_id"] == "v2-a"
    stored["reviewer"] = "被篡改的文件审阅"
    stored["comment"] = "被篡改的文件备注"
    stored["draft_id"] = "not-the-index"
    stored["decided_at"] = "2099-01-01T00:00:00+00:00"
    stored["source"] = "tampered-source"
    approval_path.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    history_path = out / "runs" / "demo-sunscreen" / "versions.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))
    latest = history["versions"][-1]
    assert latest["version"] == "v2"
    assert latest["approved_draft_id"] == "v2-a"
    latest["approval_reviewer"] = ""
    latest["approval_comment"] = "索引备注赢了"
    history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    drafts = json.loads((version_dir / "drafts.json").read_text(encoding="utf-8"))
    body = drafts["drafts"][0]["text"]
    assert body
    before = _snapshot(out)
    extract_module = importlib.import_module("mcw.stages.extract")
    confirm_module = importlib.import_module("mcw.stages.confirm")
    monkeypatch.setattr(extract_module, "extract", fail)
    monkeypatch.setattr(confirm_module, "confirm", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.pipeline.confirm", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.models.ExtractedFacts.from_dict", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.cli.score_text", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    code = main(["approvals", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有确认" not in text
    assert APPROVALS_INVENTORY_NOTE in text
    assert "转化率" in text
    assert "发布闸门" in text
    assert "approvals runs=1 listed=1 pending=0 approved=1 rejected=0 other=0" in text
    assert (
        "demo-sunscreen | sunscreen-xhs | v2 | 小红书 | approved | — | draft v2-a | "
        "decided 2099-01-01T00:00:00+00:00 | tampered-source | 索引备注赢了"
    ) in text
    assert "被篡改的文件审阅" not in text
    assert "被篡改的文件备注" not in text
    assert "not-the-index" not in text
    assert "提交人" not in text
    assert "版本备注" not in text
    assert "林可" not in text
    assert body not in text
    assert "v1-a" not in text

    code = main(["approvals", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_approvals"
    assert payload["not_business_conversion"] is True
    assert payload["note"] == APPROVALS_INVENTORY_NOTE
    assert payload["n"] == 1
    assert payload["n_listed"] == 1
    assert payload["n_approved"] == 1
    row = payload["approvals"][0]
    assert row["run_id"] == "demo-sunscreen"
    assert row["version"] == "v2"
    assert row["brief_id"] == "sunscreen-xhs"
    assert row["approval_status"] == "approved"
    assert row["reviewer"] == ""
    assert row["comment"] == "索引备注赢了"
    assert row["approved_draft_id"] == "v2-a"
    assert row["decided_at"] == "2099-01-01T00:00:00+00:00"
    assert row["approval_source"] == "tampered-source"
    assert row["channel"] == "xiaohongshu"
    assert "overall" not in row
    assert "text" not in row


def _write_approval_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    record_extra: dict | None = None,
    approval: object | None = None,
    *,
    raw_approval: str | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {"version": "v1", "created_at": created_at}
    if record_extra:
        record.update(record_extra)
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    if raw_approval is not None:
        (version_dir / "approval.json").write_text(raw_approval, encoding="utf-8")
    elif approval is not None:
        _write_json(version_dir / "approval.json", approval)


def test_prompts_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["prompts", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有提示词" in captured.out
    assert "prompts runs=0 listed=0 with_prompts=0 without_prompts=0" in captured.out
    assert "by_brief: —" in captured.out
    assert "by_channel: —" in captured.out
    assert "by_template: —" in captured.out
    assert "by_backend: —" in captured.out
    assert f"note: {PROMPTS_INVENTORY_NOTE}" in captured.out
    assert "不是重新拼出来的模板" in captured.out
    assert "转化率" in captured.out
    assert "system:" not in captured.out
    assert "user:" not in captured.out
    assert captured.err == ""

    code = main(["prompts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["prompts"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["n_with_prompts"] == 0
    assert payload["n_without_prompts"] == 0
    assert payload["kind"] == "stored_prompts"
    assert payload["note"] == PROMPTS_INVENTORY_NOTE
    assert payload["not_business_conversion"] is True

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["prompts", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有提示词" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err
    assert "prompts runs=0 listed=0 with_prompts=0 without_prompts=0" in captured.out
    assert f"note: {PROMPTS_INVENTORY_NOTE}" in captured.out


def test_prompts_text_json_and_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    system = "只用事实"
    user = "写一条小红书\n不要新增功效"
    _write_prompt_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        {
            "template_id": "prompt-template-v1",
            "system": system,
            "user": user,
            "backend": "mock",
            "model": "fixture-model",
            "angles": ["痛点切入", 2, "卖点清单"],
            "channel": "douyin",
            "brief_id": "stored-coffee",
        },
        record_extra={"backend": "index-backend", "model": "index-model"},
        manifest_extra={"backend": "manifest-backend", "model": "manifest-model"},
    )
    _write_json(
        out / "runs" / "zzz" / "prompts.json",
        {"template_id": "root-template", "system": "根目录系统", "user": "根目录提示词"},
    )
    _write_prompt_run(
        out,
        "quiet",
        "creditcard-official",
        "2024-02-01T00:00:00+00:00",
        "official_site",
        "官网",
        None,
    )
    _write_prompt_run(
        out,
        "bad",
        "bad-brief",
        "2024-03-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        None,
        raw_prompts="{",
    )
    _write_prompt_run(
        out,
        "blank",
        "fitness-douyin",
        "2024-04-01T00:00:00+00:00",
        "douyin",
        "抖音",
        {},
        record_extra={"backend": "index-backend", "model": None, "system": "INDEX SYSTEM SHOULD NOT APPEAR"},
        manifest_extra={"model": "manifest-model"},
    )
    _write_prompt_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {
            "template_id": "prompt-template-v1",
            "system": "系统甲",
            "user": "用户甲",
            "backend": "openai",
            "model": "gpt-test",
            "angles": ["场景故事"],
        },
    )
    bare_system = "燕麦系统"
    _write_prompt_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        {
            "template_id": "hand-template",
            "system": bare_system,
            "user": "",
            "backend": "",
            "model": "",
            "angles": [],
        },
        record_extra={"backend": "index-should-not-win"},
    )
    (out / "runs" / "nope").mkdir(parents=True)
    before = _snapshot(out)
    code = main(["prompts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    lines = text.splitlines()
    assert "没有提示词" not in text
    zzz = _header_index(lines, "coffee-wechat")
    assert lines[zzz] == (
        "zzz | coffee-wechat | v1 | 微信公众号 | prompt-template-v1 | mock | fixture-model | "
        f"angles 2 痛点切入、卖点清单 | system_chars {len(system)} | user_chars {len(user)}"
    )
    assert lines[zzz + 1 : zzz + 9] == [
        "system:",
        "```text",
        system,
        "```",
        "user:",
        "```text",
        "写一条小红书",
        "不要新增功效",
    ]
    assert lines[zzz + 9] == "```"
    blank = _header_index(lines, "fitness-douyin")
    assert lines[blank] == (
        "blank | fitness-douyin | v1 | 抖音 | — | index-backend | manifest-model | "
        "angles 0 | system_chars — | user_chars —"
    )
    assert lines[blank + 1] == "system: —"
    assert lines[blank + 2] == "user: —"
    aaa = _header_index(lines, "sunscreen-xhs")
    assert lines[aaa] == (
        "aaa | sunscreen-xhs | v1 | 小红书 | prompt-template-v1 | openai | gpt-test | "
        "angles 1 场景故事 | system_chars 3 | user_chars 3"
    )
    assert lines[aaa + 1 : aaa + 5] == ["system:", "```text", "系统甲", "```"]
    assert lines[aaa + 5 : aaa + 9] == ["user:", "```text", "用户甲", "```"]
    bare = _header_index(lines, "kidsnack-ecommerce")
    assert lines[bare] == (
        "bare | kidsnack-ecommerce | v1 | unknown | hand-template | — | — | "
        f"angles 0 | system_chars {len(bare_system)} | user_chars 0"
    )
    assert lines[bare + 1 : bare + 5] == ["system:", "```text", bare_system, "```"]
    assert lines[bare + 5 : bare + 9] == ["user:", "```text", "", "```"]
    assert text.index("zzz |") < text.index("blank |") < text.index("aaa |") < text.index("bare |")
    assert "quiet" not in text
    assert "bad-brief" not in text
    assert "bad |" not in text
    assert "根目录提示词" not in text
    assert "根目录系统" not in text
    assert "stored-coffee" not in text
    assert "INDEX SYSTEM SHOULD NOT APPEAR" not in text
    assert "index-should-not-win" not in text
    assert "prompts runs=6 listed=4 with_prompts=4 without_prompts=2" in text
    assert "by_brief: coffee-wechat 1, fitness-douyin 1, kidsnack-ecommerce 1, sunscreen-xhs 1" in text
    assert "by_channel: douyin 1, unknown 1, wechat 1, xiaohongshu 1" in text
    assert "by_template: prompt-template-v1 2, hand-template 1, unknown 1" in text
    assert "by_backend: index-backend 1, mock 1, openai 1, unknown 1" in text
    assert f"note: {PROMPTS_INVENTORY_NOTE}" in text
    assert "不是重新拼出来的模板" in text
    assert "转化率" in text

    code = main(["prompts", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    payload = json.loads(raw.out)
    assert payload["n"] == 6
    assert payload["n_with_prompts"] == 4
    assert payload["n_without_prompts"] == 2
    assert payload["n_listed"] == 4
    assert payload["skipped"] == ["nope"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == PROMPTS_INVENTORY_NOTE
    assert payload["kind"] == "stored_prompts"
    assert payload["filters"]["run"] is None
    assert payload["filters"]["version"] is None
    assert payload["filters"]["channel"] is None
    assert payload["filters"]["brief"] is None
    assert payload["filters"]["template"] is None
    assert payload["filters"]["backend"] is None
    assert [row["run_id"] for row in payload["prompts"]] == ["zzz", "blank", "aaa", "bare"]
    assert payload["prompts"][0]["brief_id"] == "coffee-wechat"
    assert payload["prompts"][0]["channel"] == "wechat"
    assert payload["prompts"][0]["channel_label"] == "微信公众号"
    assert payload["prompts"][0]["backend"] == "mock"
    assert payload["prompts"][0]["model"] == "fixture-model"
    assert payload["prompts"][0]["angles"] == ["痛点切入", "卖点清单"]
    assert payload["prompts"][0]["n_angles"] == 2
    assert payload["prompts"][0]["user"] == user
    assert payload["prompts"][0]["n_user_chars"] == len(user)
    assert payload["prompts"][1]["template_id"] is None
    assert payload["prompts"][1]["system"] is None
    assert payload["prompts"][1]["user"] is None
    assert payload["prompts"][1]["backend"] == "index-backend"
    assert payload["prompts"][1]["model"] == "manifest-model"
    assert payload["prompts"][1]["angles"] == []
    assert payload["prompts"][3]["channel"] == "unknown"
    assert payload["prompts"][3]["backend"] == ""
    assert payload["prompts"][3]["user"] == ""
    assert payload["prompts"][3]["n_user_chars"] == 0
    assert "douyin" not in json.dumps(payload["prompts"][0], ensure_ascii=False)
    assert "stored-coffee" not in json.dumps(payload["prompts"], ensure_ascii=False)

    code = main(
        [
            "prompts",
            "--channel",
            "xhs",
            "--brief",
            "sunscreen-xhs",
            "--template",
            "prompt-template-v1",
            "--backend",
            "openai",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | 小红书 | prompt-template-v1 | openai | gpt-test" in filtered
    assert "用户甲" in filtered
    assert "zzz |" not in filtered
    assert "blank |" not in filtered
    assert "bare |" not in filtered
    assert "prompts runs=6 listed=1 with_prompts=4 without_prompts=2" in filtered

    code = main(["prompts", "--brief", "sunscreen-xhs", "--channel", "wechat", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有提示词" in empty
    assert "prompts runs=6 listed=0 with_prompts=4 without_prompts=2" in empty
    assert "by_brief: —" in empty
    assert "by_template: —" in empty
    assert "by_backend: —" in empty
    assert PROMPTS_INVENTORY_NOTE in empty

    code = main(["prompts", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in unknown["prompts"]] == ["bare"]
    assert unknown["n_with_prompts"] == 4
    assert unknown["n_listed"] == 1
    assert unknown["prompts"][0]["channel"] == "unknown"

    code = main(["prompts", "--channel", " XHS ", "--template", "hand-template", "--out", str(out)])
    assert code == 0
    missed = capsys.readouterr().out
    assert "没有提示词" in missed
    assert "prompts runs=6 listed=0 with_prompts=4 without_prompts=2" in missed

    code = main(["prompts", "--backend", "", "--template", "hand-template", "--out", str(out), "--json"])
    assert code == 0
    blanks = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in blanks["prompts"]] == ["bare"]
    assert blanks["prompts"][0]["backend"] == ""
    assert blanks["n_with_prompts"] == 4
    assert blanks["filters"]["backend"] == ""
    assert blanks["filters"]["template"] == "hand-template"


def test_prompts_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_prompt_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        {"template_id": "prompt-template-v1", "system": "系统", "user": "用户", "backend": "mock"},
    )
    code = main(["prompts", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["prompts", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["prompts", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["prompts", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_prompts_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    for version, system, user in (("v1", "旧系统", "旧用户"), ("v2", "新系统", "新用户保留声明")):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        _write_json(
            directory / "prompts.json",
            {
                "template_id": f"template-{version}",
                "system": system,
                "user": user,
                "backend": "mock",
                "model": version,
                "angles": ["痛点切入"],
            },
        )
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                    "backend": "old-backend",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                    "backend": "index-backend",
                },
            ],
        },
    )
    _write_json(run / "prompts.json", {"template_id": "root-template", "system": "根目录系统", "user": "根目录提示词"})
    quiet = out / "runs" / "quiet"
    quiet.mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "coffee-wechat"})
    _write_json(
        quiet / "versions.json",
        {
            "run_id": "quiet",
            "versions": [{"version": "v1", "created_at": "2024-03-01T00:00:00+00:00"}],
        },
    )

    code = main(["prompts", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert (
        "sun | sunscreen-xhs | v2 | 小红书 | template-v2 | mock | v2 | "
        "angles 1 痛点切入 | system_chars 3 | user_chars 7"
    ) in text
    assert "新系统" in text
    assert "新用户保留声明" in text
    assert "旧用户" not in text
    assert "旧系统" not in text
    assert "根目录提示词" not in text
    assert "根目录系统" not in text
    assert "prompts runs=2 listed=1 with_prompts=1 without_prompts=1" in text

    code = main(["prompts", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["n_with_prompts"] == 1
    assert payload["prompts"][0]["version"] == "v1"
    assert payload["prompts"][0]["template_id"] == "template-v1"
    assert payload["prompts"][0]["system"] == "旧系统"
    assert payload["prompts"][0]["user"] == "旧用户"
    assert payload["prompts"][0]["backend"] == "mock"
    assert payload["prompts"][0]["model"] == "v1"
    assert payload["prompts"][0]["channel"] == "wechat"
    assert payload["prompts"][0]["channel_label"] == "微信公众号"
    assert "新用户保留声明" not in json.dumps(payload["prompts"], ensure_ascii=False)
    assert "根目录提示词" not in json.dumps(payload["prompts"], ensure_ascii=False)


def test_prompts_continue_run_prints_stored_revision_note(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("prompts must not rebuild a template, extract, or call a model")

    out = tmp_path / "out"
    comment = "保留声明，删掉多余修饰"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
                "--comment",
                "初稿",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--continue-run",
                "demo-sunscreen",
                "--reviewer",
                "林可",
                "--comment",
                comment,
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    v1_path = out / "runs" / "demo-sunscreen" / "versions" / "v1" / "prompts.json"
    v2_path = out / "runs" / "demo-sunscreen" / "versions" / "v2" / "prompts.json"
    root_path = out / "runs" / "demo-sunscreen" / "prompts.json"
    v1_prompts = json.loads(v1_path.read_text(encoding="utf-8"))
    v2_prompts = json.loads(v2_path.read_text(encoding="utf-8"))
    assert comment not in v1_prompts["user"]
    assert "审阅意见" not in v1_prompts["user"]
    assert comment in v2_prompts["user"]
    assert v2_prompts["user"] != v1_prompts["user"]
    assert v2_prompts["backend"] == "mock"
    assert v2_prompts["template_id"]
    original_user = v2_prompts["user"]
    original_system = v2_prompts["system"]
    extract_module = importlib.import_module("mcw.stages.extract")
    generate_module = importlib.import_module("mcw.stages.generate")
    templates_module = importlib.import_module("mcw.prompts.templates")
    monkeypatch.setattr(extract_module, "extract", fail)
    monkeypatch.setattr(generate_module, "prepare_generation", fail)
    monkeypatch.setattr(generate_module, "build_prompts", fail)
    monkeypatch.setattr(templates_module, "build_prompts", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.pipeline.prepare_generation", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.models.ExtractedFacts.from_dict", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("mcw.textutil.char_count", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    before = _snapshot(out)
    code = main(["prompts", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有提示词" not in text
    assert PROMPTS_INVENTORY_NOTE in text
    assert "不是重新拼出来的模板" in text
    assert "转化率" in text
    assert "prompts runs=1 listed=1 with_prompts=1 without_prompts=0" in text
    assert "demo-sunscreen | sunscreen-xhs | v2 | 小红书" in text
    assert v2_prompts["template_id"] in text
    assert "| mock |" in text
    assert original_system in text
    assert original_user in text
    assert comment in text
    headers = [line for line in text.splitlines() if line.startswith("demo-sunscreen |")]
    assert headers
    assert all("| v2 |" in line for line in headers)
    assert all("| v1 |" not in line for line in headers)

    code = main(["prompts", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_prompts"
    assert payload["not_business_conversion"] is True
    assert payload["note"] == PROMPTS_INVENTORY_NOTE
    assert payload["n"] == 1
    assert payload["n_listed"] == 1
    assert payload["n_with_prompts"] == 1
    row = payload["prompts"][0]
    assert row["run_id"] == "demo-sunscreen"
    assert row["version"] == "v2"
    assert row["brief_id"] == "sunscreen-xhs"
    assert row["template_id"] == v2_prompts["template_id"]
    assert row["backend"] == "mock"
    assert row["system"] == original_system
    assert row["user"] == original_user
    assert comment in row["user"]
    assert row["user"] != v1_prompts["user"]
    assert row["angles"] == v2_prompts["angles"]
    assert row["n_angles"] == len(v2_prompts["angles"])
    assert row["n_user_chars"] == len(original_user)
    assert row["channel"] == "xiaohongshu"

    tampered_user = "ONLY-THE-STORED-SHEET\n" + comment
    tampered_system = "STORED-SYSTEM-NOT-A-TEMPLATE"
    v2_prompts["user"] = tampered_user
    v2_prompts["system"] = tampered_system
    v2_path.write_text(json.dumps(v2_prompts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code = main(["prompts", "demo-sunscreen", "--out", str(out)])
    assert code == 0
    tampered_text = capsys.readouterr().out
    assert tampered_user in tampered_text
    assert tampered_system in tampered_text
    assert original_user not in tampered_text
    assert "请基于下列事实清单" not in tampered_text
    assert json.loads(root_path.read_text(encoding="utf-8"))["user"] == original_user
    assert original_user not in tampered_text

    code = main(["prompts", "demo-sunscreen", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    older = json.loads(capsys.readouterr().out)
    assert older["prompts"][0]["version"] == "v1"
    assert older["prompts"][0]["user"] == v1_prompts["user"]
    assert comment not in older["prompts"][0]["user"]
    assert tampered_user not in older["prompts"][0]["user"]


def test_prompts_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["prompts", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--channel" in text
    assert "--brief" in text
    assert "--template" in text
    assert "--backend" in text
    assert "只读" in text
    assert "不调用模型" in text
    assert "不重新拼模板" in text
    assert "不是转化率" in text

    code = main(["--help"])
    assert code == 0
    assert "prompts" in capsys.readouterr().out


def test_reports_empty(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "empty"
    code = main(["reports", "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有报告" in captured.out
    assert "reports runs=0 listed=0 with_reports=0 without_reports=0" in captured.out
    assert "by_brief: —" in captured.out
    assert "by_channel: —" in captured.out
    assert "by_backend: —" in captured.out
    assert f"note: {REPORTS_INVENTORY_NOTE}" in captured.out
    assert "不是重新渲染" in captured.out
    assert "转化率" in captured.out
    assert "```text" not in captured.out
    assert captured.err == ""

    code = main(["reports", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["reports"] == []
    assert payload["skipped"] == []
    assert payload["n"] == 0
    assert payload["n_listed"] == 0
    assert payload["n_with_reports"] == 0
    assert payload["n_without_reports"] == 0
    assert payload["kind"] == "stored_reports"
    assert payload["note"] == REPORTS_INVENTORY_NOTE
    assert payload["not_business_conversion"] is True
    assert "report.md" in payload["note"]

    junk_only = tmp_path / "junk-only"
    (junk_only / "runs" / "nope").mkdir(parents=True)
    code = main(["reports", "--out", str(junk_only)])
    assert code == 0
    captured = capsys.readouterr()
    assert "没有报告" in captured.out
    assert "nope" not in captured.out
    assert "跳过无效运行目录: nope" in captured.err
    assert "reports runs=0 listed=0 with_reports=0 without_reports=0" in captured.out
    assert f"note: {REPORTS_INVENTORY_NOTE}" in captured.out


def test_reports_text_json_and_filters(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("reports must not re-render, extract, score, or call a model")

    out = tmp_path / "out"
    zzz_body = "咖啡报告  \n没有换行结尾\noverall 999"
    aaa_body = "# 小红书报告\n第二行\n"
    bare_body = " 燕麦报告 "
    _write_report_run(
        out,
        "zzz",
        "coffee-wechat",
        "2024-01-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        zzz_body,
        record_extra={"backend": "mock", "model": "fixture-model", "overall_score": 100},
        manifest_extra={"backend": "not-the-index-backend", "model": "not-the-index-model"},
    )
    (out / "runs" / "zzz" / "report.md").write_text("根目录报告不该出现", encoding="utf-8")
    zzz_version = out / "runs" / "zzz" / "versions" / "v1"
    (zzz_version / "scores.json").write_text('{"note": "FROM-SCORES-JSON"}', encoding="utf-8")
    (zzz_version / "drafts.json").write_text('{"text": "FROM-DRAFTS-JSON"}', encoding="utf-8")
    (zzz_version / "checklist.json").write_text('{"message": "FROM-CHECKLIST-JSON"}', encoding="utf-8")
    _write_report_run(
        out,
        "quiet",
        "creditcard-official",
        "2024-02-01T00:00:00+00:00",
        "official_site",
        "官网",
        None,
    )
    quiet_version = out / "runs" / "quiet" / "versions" / "v1"
    (quiet_version / "scores.json").write_text('{"note": "FROM-SCORES-JSON"}', encoding="utf-8")
    (quiet_version / "drafts.json").write_text('{"text": "FROM-DRAFTS-JSON"}', encoding="utf-8")
    (quiet_version / "checklist.json").write_text('{"message": "FROM-CHECKLIST-JSON"}', encoding="utf-8")
    _write_report_run(
        out,
        "bad",
        "bad-brief",
        "2024-03-01T00:00:00+00:00",
        "wechat",
        "微信公众号",
        None,
        report_is_dir=True,
    )
    nested = out / "runs" / "bad" / "versions" / "v1" / "report.md" / "nested.md"
    nested.write_text("NESTED-SHOULD-NOT-APPEAR", encoding="utf-8")
    _write_report_run(
        out,
        "blank",
        "fitness-douyin",
        "2024-04-01T00:00:00+00:00",
        "douyin",
        "抖音",
        "",
        record_extra={"backend": None, "model": 3},
        manifest_extra={"backend": "manifest-backend", "model": "manifest-model"},
    )
    _write_report_run(
        out,
        "aaa",
        "sunscreen-xhs",
        "2024-05-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        aaa_body,
        record_extra={"backend": "openai", "model": "gpt-test", "overall_score": 88},
    )
    _write_report_run(
        out,
        "bare",
        "kidsnack-ecommerce",
        "2024-06-01T00:00:00+00:00",
        None,
        None,
        bare_body,
        record_extra={"backend": "", "model": ""},
        manifest_extra={"backend": "should-not-win", "model": "should-not-win-model"},
    )
    _write_report_run(
        out,
        "garbled",
        "garbled-brief",
        "2024-07-01T00:00:00+00:00",
        "weibo",
        "微博",
        None,
        raw_report=b"\xffFROM-BAD-BYTES",
    )
    (out / "runs" / "nope").mkdir(parents=True)
    monkeypatch.setattr("mcw.store.render_report", fail)
    monkeypatch.setattr("mcw.report.render_report", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    before = _snapshot(out)
    code = main(["reports", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    assert "跳过无效运行目录: nope" in captured.err
    text = captured.out
    lines = text.splitlines()
    assert "没有报告" not in text
    zzz = _header_index(lines, "coffee-wechat")
    assert lines[zzz] == (
        "zzz | coffee-wechat | v1 | 微信公众号 | mock | fixture-model | "
        f"chars {len(zzz_body)}"
    )
    assert lines[zzz + 1 : zzz + 6] == [
        "```text",
        "咖啡报告  ",
        "没有换行结尾",
        "overall 999",
        "```",
    ]
    blank = _header_index(lines, "fitness-douyin")
    assert lines[blank] == (
        "blank | fitness-douyin | v1 | 抖音 | manifest-backend | manifest-model | chars 0"
    )
    assert lines[blank + 1 : blank + 4] == ["```text", "", "```"]
    aaa = _header_index(lines, "sunscreen-xhs")
    assert lines[aaa] == (
        "aaa | sunscreen-xhs | v1 | 小红书 | openai | gpt-test | "
        f"chars {len(aaa_body)}"
    )
    assert lines[aaa + 1 : aaa + 5] == ["```text", "# 小红书报告", "第二行", "```"]
    bare = _header_index(lines, "kidsnack-ecommerce")
    assert lines[bare] == f"bare | kidsnack-ecommerce | v1 | unknown | chars {len(bare_body)}"
    assert lines[bare + 1 : bare + 4] == ["```text", bare_body, "```"]
    assert text.index("zzz |") < text.index("blank |") < text.index("aaa |") < text.index("bare |")
    assert "quiet" not in text
    assert "bad-brief" not in text
    assert "bad |" not in text
    assert "garbled" not in text
    assert "根目录报告不该出现" not in text
    assert "FROM-SCORES-JSON" not in text
    assert "FROM-DRAFTS-JSON" not in text
    assert "FROM-CHECKLIST-JSON" not in text
    assert "NESTED-SHOULD-NOT-APPEAR" not in text
    assert "FROM-BAD-BYTES" not in text
    assert "not-the-index-backend" not in text
    assert "not-the-index-model" not in text
    assert "should-not-win" not in text
    assert "reports runs=7 listed=4 with_reports=4 without_reports=3" in text
    assert "by_brief: coffee-wechat 1, fitness-douyin 1, kidsnack-ecommerce 1, sunscreen-xhs 1" in text
    assert "by_channel: douyin 1, unknown 1, wechat 1, xiaohongshu 1" in text
    assert "by_backend: manifest-backend 1, mock 1, openai 1, unknown 1" in text
    assert f"note: {REPORTS_INVENTORY_NOTE}" in text
    assert "不是重新渲染" in text
    assert "转化率" in text

    code = main(["reports", "--out", str(out), "--json"])
    assert code == 0
    raw = capsys.readouterr()
    assert raw.err == ""
    payload = json.loads(raw.out)
    assert payload["n"] == 7
    assert payload["n_with_reports"] == 4
    assert payload["n_without_reports"] == 3
    assert payload["n_listed"] == 4
    assert payload["skipped"] == ["nope"]
    assert payload["not_business_conversion"] is True
    assert payload["note"] == REPORTS_INVENTORY_NOTE
    assert payload["kind"] == "stored_reports"
    assert payload["filters"] == {"run": None, "version": None, "channel": None, "brief": None}
    assert [row["run_id"] for row in payload["reports"]] == ["zzz", "blank", "aaa", "bare"]
    first = payload["reports"][0]
    assert first["brief_id"] == "coffee-wechat"
    assert first["version"] == "v1"
    assert first["channel"] == "wechat"
    assert first["channel_label"] == "微信公众号"
    assert first["backend"] == "mock"
    assert first["model"] == "fixture-model"
    assert first["text"] == zzz_body
    assert first["n_chars"] == len(zzz_body)
    assert not zzz_body.endswith("\n")
    assert "overall" not in first
    assert "overall_score" not in first
    assert payload["reports"][1]["text"] == ""
    assert payload["reports"][1]["n_chars"] == 0
    assert payload["reports"][1]["backend"] == "manifest-backend"
    assert payload["reports"][1]["model"] == "manifest-model"
    assert "overall" not in payload["reports"][1]
    assert payload["reports"][2]["text"] == aaa_body
    assert payload["reports"][2]["n_chars"] == len(aaa_body)
    assert aaa_body.endswith("\n")
    assert payload["reports"][2]["backend"] == "openai"
    assert payload["reports"][3]["text"] == bare_body
    assert payload["reports"][3]["n_chars"] == len(bare_body)
    assert payload["reports"][3]["channel"] == "unknown"
    assert payload["reports"][3]["channel_label"] == "unknown"
    assert payload["reports"][3]["backend"] == ""
    assert payload["reports"][3]["model"] == ""
    assert "根目录报告不该出现" not in json.dumps(payload["reports"], ensure_ascii=False)
    assert "FROM-SCORES-JSON" not in json.dumps(payload, ensure_ascii=False)

    code = main(
        ["reports", "--channel", "xhs", "--brief", "sunscreen-xhs", "--out", str(out)]
    )
    assert code == 0
    filtered = capsys.readouterr().out
    assert "aaa | sunscreen-xhs | v1 | 小红书 | openai | gpt-test" in filtered
    assert "# 小红书报告" in filtered
    assert "zzz |" not in filtered
    assert "blank |" not in filtered
    assert "bare |" not in filtered
    assert "reports runs=7 listed=1 with_reports=4 without_reports=3" in filtered

    code = main(["reports", "--channel", "小红书", "--out", str(out), "--json"])
    assert code == 0
    label = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in label["reports"]] == ["aaa"]
    assert label["n_with_reports"] == 4
    assert label["n_listed"] == 1

    code = main(["reports", "--channel", "xiaohongshu", "--brief", "sunscreen-xhs", "--out", str(out), "--json"])
    assert code == 0
    canonical = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in canonical["reports"]] == ["aaa"]
    assert canonical["reports"][0]["text"] == aaa_body

    code = main(["reports", "--brief", "sunscreen-xhs", "--channel", "wechat", "--out", str(out)])
    assert code == 0
    empty = capsys.readouterr().out
    assert "没有报告" in empty
    assert "reports runs=7 listed=0 with_reports=4 without_reports=3" in empty
    assert "by_brief: —" in empty
    assert "by_channel: —" in empty
    assert "by_backend: —" in empty
    assert REPORTS_INVENTORY_NOTE in empty

    code = main(["reports", "--channel", "unknown", "--out", str(out), "--json"])
    assert code == 0
    unknown = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in unknown["reports"]] == ["bare"]
    assert unknown["n_with_reports"] == 4
    assert unknown["n_listed"] == 1
    assert unknown["reports"][0]["channel"] == "unknown"
    assert unknown["reports"][0]["text"] == bare_body

    code = main(["reports", "--channel", "抖音", "--out", str(out), "--json"])
    assert code == 0
    douyin = json.loads(capsys.readouterr().out)
    assert [row["run_id"] for row in douyin["reports"]] == ["blank"]
    assert douyin["reports"][0]["text"] == ""
    assert douyin["reports"][0]["n_chars"] == 0
    assert douyin["n_with_reports"] == 4

    code = main(["reports", "--brief", " sunscreen-xhs", "--out", str(out)])
    assert code == 0
    missed = capsys.readouterr().out
    assert "没有报告" in missed
    assert "reports runs=7 listed=0 with_reports=4 without_reports=3" in missed

    code = main(["reports", "--channel", "not-a-channel", "--out", str(out)])
    assert code == 0
    assert "没有报告" in capsys.readouterr().out


def test_reports_named_missing_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _write_report_run(
        out,
        "sun",
        "sunscreen-xhs",
        "2024-01-01T00:00:00+00:00",
        "xiaohongshu",
        "小红书",
        "# 已保存\n",
    )
    code = main(["reports", "missing-run", "--out", str(out)])
    assert code == 2
    assert "找不到运行" in capsys.readouterr().err

    code = main(["reports", "sun", "--version", "v9", "--out", str(out)])
    assert code == 2
    assert "版本索引里没有 v9" in capsys.readouterr().err

    code = main(["reports", "--version", "v1", "--out", str(out)])
    assert code == 2
    assert "--version 需要同时提供 run id" in capsys.readouterr().err

    broken = out / "runs" / "broken"
    broken.mkdir()
    (broken / "manifest.json").write_text("{", encoding="utf-8")
    (broken / "versions.json").write_text("{", encoding="utf-8")
    code = main(["reports", "broken", "--out", str(out)])
    assert code == 2
    assert "无法读取" in capsys.readouterr().err


def test_reports_selects_latest_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    run = out / "runs" / "sun"
    older = "旧报告正文"
    newer = "新报告保留声明"
    for version, body in (("v1", older), ("v2", newer)):
        directory = run / "versions" / version
        directory.mkdir(parents=True)
        (directory / "report.md").write_text(body, encoding="utf-8")
    (run / "report.md").write_text("根目录报告不该出现", encoding="utf-8")
    _write_json(
        run / "manifest.json",
        {"run_id": "sun", "brief_id": "sunscreen-xhs", "channel": "xiaohongshu", "channel_label": "小红书"},
    )
    _write_json(
        run / "versions.json",
        {
            "run_id": "sun",
            "versions": [
                {
                    "version": "v1",
                    "created_at": "2024-01-01T00:00:00+00:00",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                    "backend": "old-backend",
                    "model": "old-model",
                },
                {
                    "version": "v2",
                    "created_at": "2024-02-01T00:00:00+00:00",
                    "channel": "xiaohongshu",
                    "channel_label": "小红书",
                    "backend": "index-backend",
                    "model": "index-model",
                },
            ],
        },
    )
    tie = out / "runs" / "tie"
    (tie / "versions" / "v2").mkdir(parents=True)
    (tie / "versions" / "v2" / "report.md").write_text("并列版本报告", encoding="utf-8")
    _write_json(tie / "manifest.json", {"run_id": "tie", "brief_id": "coffee-wechat", "backend": "manifest-tie"})
    _write_json(
        tie / "versions.json",
        {
            "run_id": "tie",
            "versions": [
                {
                    "version": "v2",
                    "created_at": "2024-01-02T00:00:00+00:00",
                    "channel": "wechat",
                    "channel_label": "微信公众号",
                    "backend": "first-backend",
                },
                {
                    "version": "v2",
                    "created_at": "2023-12-01T00:00:00+00:00",
                    "channel": "douyin",
                    "channel_label": "抖音",
                    "backend": "later-backend",
                    "model": "later-model",
                },
            ],
        },
    )
    quiet = out / "runs" / "quiet"
    quiet.mkdir(parents=True)
    _write_json(quiet / "manifest.json", {"run_id": "quiet", "brief_id": "fitness-douyin"})
    _write_json(
        quiet / "versions.json",
        {"run_id": "quiet", "versions": [{"version": "v1", "created_at": "2024-03-01T00:00:00+00:00"}]},
    )

    code = main(["reports", "--out", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "tie | coffee-wechat | v2 | 抖音 | later-backend | later-model | chars 6" in text
    assert "并列版本报告" in text
    assert "first-backend" not in text
    assert "微信公众号" not in text
    assert (
        f"sun | sunscreen-xhs | v2 | 小红书 | index-backend | index-model | chars {len(newer)}"
    ) in text
    assert newer in text
    assert older not in text
    assert "根目录报告不该出现" not in text
    assert "old-backend" not in text
    assert "reports runs=3 listed=2 with_reports=2 without_reports=1" in text

    code = main(["reports", "sun", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["n"] == 1
    assert payload["n_with_reports"] == 1
    assert payload["n_listed"] == 1
    assert payload["filters"]["run"] == "sun"
    assert payload["filters"]["version"] == "v1"
    row = payload["reports"][0]
    assert row["version"] == "v1"
    assert row["text"] == older
    assert row["n_chars"] == len(older)
    assert row["backend"] == "old-backend"
    assert row["model"] == "old-model"
    assert row["channel"] == "wechat"
    assert row["channel_label"] == "微信公众号"
    assert newer not in json.dumps(payload["reports"], ensure_ascii=False)
    assert "根目录报告不该出现" not in json.dumps(payload["reports"], ensure_ascii=False)

    code = main(["reports", "tie", "--out", str(out), "--json"])
    assert code == 0
    tied = json.loads(capsys.readouterr().out)
    assert tied["reports"][0]["version"] == "v2"
    assert tied["reports"][0]["text"] == "并列版本报告"
    assert tied["reports"][0]["n_chars"] == len("并列版本报告")
    assert tied["reports"][0]["channel"] == "douyin"
    assert tied["reports"][0]["backend"] == "later-backend"
    assert tied["reports"][0]["model"] == "later-model"
    assert tied["reports"][0]["backend"] != "manifest-tie"


def test_reports_continue_run_prints_stored_report(
    briefs_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("reports must not re-render, extract, score, or call a model")

    out = tmp_path / "out"
    comment = "保留声明，删掉多余修饰"
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--run-id",
                "demo-sunscreen",
                "--out",
                str(out),
                "--comment",
                "初稿",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "run",
                str(briefs_dir / "sunscreen-xhs.yaml"),
                "--mock",
                "--continue-run",
                "demo-sunscreen",
                "--reviewer",
                "林可",
                "--comment",
                comment,
                "--out",
                str(out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    root = out / "runs" / "demo-sunscreen"
    v1_path = root / "versions" / "v1" / "report.md"
    v2_path = root / "versions" / "v2" / "report.md"
    root_path = root / "report.md"
    v1_report = v1_path.read_text(encoding="utf-8")
    v2_report = v2_path.read_text(encoding="utf-8")
    assert v1_report != v2_report
    assert "初稿" in v1_report
    assert comment in v2_report
    assert comment not in v1_report
    assert v2_report == root_path.read_text(encoding="utf-8")
    extract_module = importlib.import_module("mcw.stages.extract")
    generate_module = importlib.import_module("mcw.stages.generate")
    templates_module = importlib.import_module("mcw.prompts.templates")
    monkeypatch.setattr(extract_module, "extract", fail)
    monkeypatch.setattr(generate_module, "prepare_generation", fail)
    monkeypatch.setattr(templates_module, "build_prompts", fail)
    monkeypatch.setattr("mcw.pipeline.extract", fail)
    monkeypatch.setattr("mcw.pipeline.prepare_generation", fail)
    monkeypatch.setattr("mcw.store.render_report", fail)
    monkeypatch.setattr("mcw.report.render_report", fail)
    monkeypatch.setattr("mcw.cli.extract", fail)
    monkeypatch.setattr("mcw.cli.load_brief", fail)
    monkeypatch.setattr("mcw.schema.load_brief", fail)
    monkeypatch.setattr("mcw.models.ExtractedFacts.from_dict", fail)
    monkeypatch.setattr("mcw.cli.rescore_version", fail)
    monkeypatch.setattr("mcw.store.score_text_card", fail)
    monkeypatch.setattr("mcw.scoring.rubric.score_text", fail)
    monkeypatch.setattr("mcw.risk.rules.run_rules", fail)
    monkeypatch.setattr("urllib.request.urlopen", fail)
    before = _snapshot(out)
    code = main(["reports", "--out", str(out)])
    assert code == 0
    assert _snapshot(out) == before
    captured = capsys.readouterr()
    text = captured.out
    assert captured.err == ""
    assert "没有报告" not in text
    assert REPORTS_INVENTORY_NOTE in text
    assert "不是重新渲染" in text
    assert "转化率" in text
    assert "reports runs=1 listed=1 with_reports=1 without_reports=0" in text
    assert "demo-sunscreen | sunscreen-xhs | v2 | 小红书 | mock" in text
    assert v2_report in text
    assert v1_report not in text
    assert comment in text
    headers = [line for line in text.splitlines() if line.startswith("demo-sunscreen |")]
    assert headers == [
        f"demo-sunscreen | sunscreen-xhs | v2 | 小红书 | mock | chars {len(v2_report)}"
    ]

    code = main(["reports", "--out", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kind"] == "stored_reports"
    assert payload["not_business_conversion"] is True
    assert payload["note"] == REPORTS_INVENTORY_NOTE
    assert payload["n"] == 1
    assert payload["n_listed"] == 1
    assert payload["n_with_reports"] == 1
    assert payload["n_without_reports"] == 0
    row = payload["reports"][0]
    assert row["run_id"] == "demo-sunscreen"
    assert row["version"] == "v2"
    assert row["brief_id"] == "sunscreen-xhs"
    assert row["text"] == v2_report
    assert row["n_chars"] == len(v2_report)
    assert row["backend"] == "mock"
    assert row["model"] is None
    assert row["channel"] == "xiaohongshu"
    assert "overall" not in row
    assert row["text"] != v1_report

    tampered = "ONLY-THE-STORED-REPORT"
    v2_path.write_text(tampered, encoding="utf-8")
    code = main(["reports", "demo-sunscreen", "--out", str(out), "--json"])
    assert code == 0
    tampered_payload = json.loads(capsys.readouterr().out)
    stored = tampered_payload["reports"][0]
    assert stored["version"] == "v2"
    assert stored["text"] == tampered
    assert stored["n_chars"] == len(tampered)
    assert not tampered.endswith("\n")
    assert v2_report not in stored["text"]
    assert root_path.read_text(encoding="utf-8") == v2_report

    code = main(["reports", "demo-sunscreen", "--version", "v1", "--out", str(out), "--json"])
    assert code == 0
    older = json.loads(capsys.readouterr().out)
    assert older["reports"][0]["version"] == "v1"
    assert older["reports"][0]["text"] == v1_report
    assert older["reports"][0]["n_chars"] == len(v1_report)
    assert comment not in older["reports"][0]["text"]
    assert tampered not in older["reports"][0]["text"]


def test_reports_help(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["reports", "--help"])
    assert code == 0
    text = capsys.readouterr().out
    assert "report.md" in text
    assert "--out" in text
    assert "--json" in text
    assert "--version" in text
    assert "--channel" in text
    assert "--brief" in text
    assert "只读" in text
    assert "不调用模型" in text
    assert "不重新渲染" in text
    assert "不是转化率" in text

    code = main(["--help"])
    assert code == 0
    assert "reports" in capsys.readouterr().out


def _write_prompt_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    prompts: object | None,
    *,
    raw_prompts: str | None = None,
    record_extra: dict | None = None,
    manifest_extra: dict | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {
        "version": "v1",
        "created_at": created_at,
        "approval_status": "pending",
        "overall_score": 100,
    }
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    if manifest_extra:
        manifest.update(manifest_extra)
    if record_extra:
        record.update(record_extra)
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    if raw_prompts is not None:
        (version_dir / "prompts.json").write_text(raw_prompts, encoding="utf-8")
    elif prompts is not None:
        _write_json(version_dir / "prompts.json", prompts)


def _write_report_run(
    out: Path,
    run_id: str,
    brief_id: str,
    created_at: str,
    channel: str | None,
    channel_label: str | None,
    report: str | None,
    *,
    raw_report: bytes | None = None,
    report_is_dir: bool = False,
    record_extra: dict | None = None,
    manifest_extra: dict | None = None,
) -> None:
    run = out / "runs" / run_id
    version_dir = run / "versions" / "v1"
    version_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"run_id": run_id, "brief_id": brief_id}
    record: dict = {
        "version": "v1",
        "created_at": created_at,
        "approval_status": "pending",
        "overall_score": 100,
    }
    if channel is not None:
        manifest["channel"] = channel
        record["channel"] = channel
    if channel_label is not None:
        manifest["channel_label"] = channel_label
        record["channel_label"] = channel_label
    if manifest_extra:
        manifest.update(manifest_extra)
    if record_extra:
        record.update(record_extra)
    _write_json(run / "manifest.json", manifest)
    _write_json(run / "versions.json", {"run_id": run_id, "versions": [record]})
    report_path = version_dir / "report.md"
    if report_is_dir:
        report_path.mkdir()
    elif raw_report is not None:
        report_path.write_bytes(raw_report)
    elif report is not None:
        report_path.write_text(report, encoding="utf-8")
