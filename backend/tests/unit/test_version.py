"""Verify the package version is well formed and consistent with settings."""

from __future__ import annotations

import re

import pytest

import groundcontrol
from groundcontrol.config.settings import Settings

_SEMVER = re.compile(r"^\d+\.\d+\.\d+([-.+][0-9A-Za-z.-]+)?$")


@pytest.mark.unit
def test_version_is_semver_like() -> None:
    assert groundcontrol.__version__
    assert _SEMVER.fullmatch(groundcontrol.__version__)


@pytest.mark.unit
def test_settings_version_matches_package_version() -> None:
    assert Settings().version == groundcontrol.__version__
