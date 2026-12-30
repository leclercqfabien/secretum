# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Configuration of the three Secretum folders (TR-08) and the data root layout.

Each folder has a default and may be changed, in order of precedence, by:

1. an environment variable (``SECRETUM_DATA_ROOT``, ``SECRETUM_SOURCES``,
   ``SECRETUM_OUTPUTS``);
2. the configuration file ``~/.config/secretum/config.toml`` (or the file named by
   ``SECRETUM_CONFIG``), with the keys ``data_root``, ``sources`` and ``outputs``.

Error messages name the setting, never the path or its content.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from secretum.codes import CATEGORIES

__all__ = [
    "Config",
    "ConfigError",
    "DataRootLayout",
    "StudyConfig",
    "is_participant_pattern",
    "load_config",
    "load_study_config",
]

DEFAULT_DATA_ROOT = "~/IA/Secretum"
DEFAULT_SOURCES = "~/IA/Confidentiel"
DEFAULT_OUTPUTS = "~/IA/Sorties-IA"
DEFAULT_CONFIG_FILE = "~/.config/secretum/config.toml"

_KEYS: dict[str, tuple[str, str]] = {
    # key: (environment variable, default)
    "data_root": ("SECRETUM_DATA_ROOT", DEFAULT_DATA_ROOT),
    "sources": ("SECRETUM_SOURCES", DEFAULT_SOURCES),
    "outputs": ("SECRETUM_OUTPUTS", DEFAULT_OUTPUTS),
}

SETTING_NAMES: dict[str, str] = {
    "data_root": "data root",
    "sources": "confidential folder",
    "outputs": "outputs folder",
}


class ConfigError(Exception):
    """The configuration is invalid. The message quotes no path."""


@dataclass(frozen=True)
class Config:
    """The three separate folders of SR-03."""

    data_root: Path
    sources: Path
    """The confidential folder: restored files (SR-13). Source documents may be anywhere."""
    outputs: Path

    def folders(self) -> dict[str, Path]:
        """Return the folders by setting key."""
        return {"data_root": self.data_root, "sources": self.sources, "outputs": self.outputs}


def _expand(value: str, home: Path, setting: str) -> Path:
    if value == "~":
        path = home
    elif value.startswith("~/"):
        path = home / value[2:]
    else:
        path = Path(value)
    if not path.is_absolute():
        raise ConfigError(f"the {SETTING_NAMES.get(setting, setting)} must be an absolute path")
    return path


def _read_file(path: Path) -> dict[str, str]:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError):
        raise ConfigError("the configuration file cannot be read") from None
    unknown = sorted(set(data) - set(_KEYS))
    if unknown:
        raise ConfigError("the configuration file has unknown keys: " + ", ".join(unknown))
    values: dict[str, str] = {}
    for key, value in data.items():
        if not isinstance(value, str) or not value:
            raise ConfigError(f"the configuration key {key} must be a non-empty string")
        values[key] = value
    return values


def load_config(environ: Mapping[str, str], home: Path) -> Config:
    """Build the configuration from defaults, the configuration file and *environ*."""
    config_file = _expand(environ.get("SECRETUM_CONFIG") or DEFAULT_CONFIG_FILE, home, "config")
    from_file = _read_file(config_file)
    resolved: dict[str, Path] = {}
    for key, (variable, default) in _KEYS.items():
        value = environ.get(variable) or from_file.get(key) or default
        resolved[key] = _expand(value, home, key)
    return Config(**resolved)


_STUDY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_RUN_ID = re.compile(r"\d{4}-\d{2}-\d{2}_R\d{4}")
_RESERVED = frozenset({"common", "logs"})


@dataclass(frozen=True)
class DataRootLayout:
    """Paths inside the data root, as in Appendix B of the SRS."""

    root: Path

    @property
    def common(self) -> Path:
        return self.root / "common"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    def study(self, study_id: str) -> Path:
        if not _STUDY_ID.fullmatch(study_id) or study_id.lower() in _RESERVED:
            raise ConfigError(
                "invalid study identifier: letters without accent, digits, dots, hyphens and"
                " underscores only, without space, starting with a letter or a digit"
            )
        return self.root / study_id

    def denylist(self, study_id: str | None = None) -> Path:
        return (self.common if study_id is None else self.study(study_id)) / "denylist.txt"

    def allowlist(self, study_id: str | None = None) -> Path:
        return (self.common if study_id is None else self.study(study_id)) / "allowlist.txt"

    def history(self, study_id: str | None = None) -> Path:
        return (self.common if study_id is None else self.study(study_id)) / "history"

    def study_config(self, study_id: str) -> Path:
        return self.study(study_id) / "study.toml"

    def proposals(self, study_id: str) -> Path:
        return self.study(study_id) / "proposals"

    def runs(self, study_id: str) -> Path:
        return self.study(study_id) / "runs"

    def run(self, study_id: str, run_id: str) -> Path:
        if not _RUN_ID.fullmatch(run_id):
            raise ConfigError("invalid run identifier")
        return self.runs(study_id) / run_id


@dataclass(frozen=True)
class StudyConfig:
    """Settings of one study, from ``<STUDY>/study.toml``."""

    participant_pattern: str | None = None
    """Pattern of participant numbers (FR-67): ``N`` digit, ``A`` capital letter, other
    characters literal, for example ``202-NN-NNN``. None when the study defines none."""
    sites_in_france: bool = True
    """Whether French towns and hospitals are looked for (FR-82). On unless the study
    says no: a study that has not answered is not left without them."""
    not_applicable: tuple[str, ...] = ()
    """Families of terms that this study does not have (FR-88): their absence from the
    denylist is not recalled. Without effect on the detection."""


_PARTICIPANT_PATTERN = re.compile(r"[A-Z0-9 ./_-]{1,64}")


def is_participant_pattern(pattern: str) -> bool:
    """Whether *pattern* can describe participant numbers (FR-67)."""
    return _PARTICIPANT_PATTERN.fullmatch(pattern) is not None and "N" in pattern


def load_study_config(layout: DataRootLayout, study_id: str) -> StudyConfig:
    """Read ``<STUDY>/study.toml``; a missing file gives the defaults."""
    path = layout.study_config(study_id)
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        return StudyConfig()
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise ConfigError(
            "the study configuration file study.toml cannot be read: the format goes between"
            ' straight quotes, for example participant_pattern = "202-NN-NNN"; a text editor'
            " may have written curly quotes"
        ) from None
    unknown = sorted(set(data) - {"participant_pattern", "sites_in_france", "not_applicable"})
    if unknown:
        raise ConfigError("the study configuration has unknown keys: " + ", ".join(unknown))
    pattern = data.get("participant_pattern")
    if pattern is not None and not (isinstance(pattern, str) and is_participant_pattern(pattern)):
        raise ConfigError(
            "the participant pattern of study.toml is invalid: N for each digit, A for a"
            " capital letter, for example 202-NN-NNN"
        )
    in_france = data.get("sites_in_france", True)
    if not isinstance(in_france, bool):
        raise ConfigError(
            "the setting sites_in_france of study.toml must be true or false, without quotes"
        )
    without = data.get("not_applicable", [])
    if not isinstance(without, list) or not all(
        isinstance(item, str) and item in CATEGORIES for item in without
    ):
        raise ConfigError(
            "the setting not_applicable of study.toml must be a list of categories, for"
            ' example ["CRO", "VENDOR"]'
        )
    return StudyConfig(pattern, in_france, tuple(without))
