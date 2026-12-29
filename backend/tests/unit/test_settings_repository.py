"""Unit tests for groundcontrol.config._repository."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from groundcontrol.config._repository import SettingsRepository

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def repo(tmp_db_path: Path) -> SettingsRepository:
    return SettingsRepository(tmp_db_path)


# ---------------------------------------------------------------------------
# Table creation
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_creates_database_file(tmp_db_path: Path) -> None:
    SettingsRepository(tmp_db_path)
    assert tmp_db_path.exists()


@pytest.mark.unit
def test_creates_parent_directories(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b" / "c" / "test.db"
    SettingsRepository(nested)
    assert nested.exists()


# ---------------------------------------------------------------------------
# get / set
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_get_missing_key_returns_none(repo: SettingsRepository) -> None:
    assert repo.get("nonexistent") is None


@pytest.mark.unit
def test_set_and_get_roundtrip(repo: SettingsRepository) -> None:
    data = {"enabled": True, "value": 42, "name": "hello"}
    repo.set("section", data)
    assert repo.get("section") == data


@pytest.mark.unit
def test_set_upserts_existing_key(repo: SettingsRepository) -> None:
    repo.set("key", {"v": 1})
    repo.set("key", {"v": 2})
    assert repo.get("key") == {"v": 2}


@pytest.mark.unit
def test_set_preserves_json_types(repo: SettingsRepository) -> None:
    data: dict[str, object] = {
        "string": "hello",
        "integer": 1,
        "float": 3.14,
        "bool_true": True,
        "bool_false": False,
        "null": None,
        "list": [1, 2, 3],
        "nested": {"a": 1},
    }
    repo.set("complex", data)
    result = repo.get("complex")
    assert result == data


# ---------------------------------------------------------------------------
# get_all / set_all
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_get_all_empty(repo: SettingsRepository) -> None:
    assert repo.get_all() == {}


@pytest.mark.unit
def test_get_all_returns_all_rows(repo: SettingsRepository) -> None:
    repo.set("general", {"start_on_login": False})
    repo.set("speech", {"language": "auto"})
    result = repo.get_all()
    assert "general" in result
    assert "speech" in result
    assert result["general"] == {"start_on_login": False}


@pytest.mark.unit
def test_set_all_batch_insert(repo: SettingsRepository) -> None:
    data = {
        "general": {"start_on_login": True},
        "speech": {"language": "en"},
        "llm": {"enabled": False},
    }
    repo.set_all(data)
    result = repo.get_all()
    assert result == data


@pytest.mark.unit
def test_set_all_upserts_existing(repo: SettingsRepository) -> None:
    repo.set("general", {"start_on_login": False})
    repo.set_all({"general": {"start_on_login": True}})
    assert repo.get("general") == {"start_on_login": True}


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_delete_removes_key(repo: SettingsRepository) -> None:
    repo.set("key", {"x": 1})
    repo.delete("key")
    assert repo.get("key") is None


@pytest.mark.unit
def test_delete_nonexistent_key_is_noop(repo: SettingsRepository) -> None:
    repo.delete("does_not_exist")  # should not raise


@pytest.mark.unit
def test_delete_only_removes_target_key(repo: SettingsRepository) -> None:
    repo.set("a", {"v": 1})
    repo.set("b", {"v": 2})
    repo.delete("a")
    assert repo.get("b") == {"v": 2}
