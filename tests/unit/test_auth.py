# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Human gate of human-only operations (SR-06, SR-07)."""

import io
import sys

import pytest

from secretum.auth import HumanConfirmationRefused, confirm_human
from secretum.host import UnsupportedHost
from secretum.host.localauth import authenticate_device_owner
from tests.unit.test_cli import FakeHost

RUN_ID = "2027-01-12_R0001"


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.mark.req("SR-07")
def test_no_terminal_is_refused_before_anything_else() -> None:
    host, prompt = FakeHost(), io.StringIO()
    with pytest.raises(HumanConfirmationRefused, match="interactive terminal"):
        confirm_human("restore", RUN_ID, stdin=io.StringIO(RUN_ID), prompt=prompt, host=host)
    assert host.reasons == [] and prompt.getvalue() == ""


@pytest.mark.req("SR-06")
@pytest.mark.parametrize("typed", ["", "2027-01-12_R0002", "yes"])
def test_the_run_id_must_be_typed(typed: str) -> None:
    host = FakeHost()
    with pytest.raises(HumanConfirmationRefused, match="run ID typed differs"):
        confirm_human(
            "restore", RUN_ID, stdin=Terminal(typed + "\n"), prompt=io.StringIO(), host=host
        )
    assert host.reasons == []


@pytest.mark.req("SR-06")
def test_macos_authentication_is_required() -> None:
    host = FakeHost(authenticated=False)
    with pytest.raises(HumanConfirmationRefused, match="authentication"):
        confirm_human("purge", RUN_ID, stdin=Terminal(RUN_ID), prompt=io.StringIO(), host=host)
    assert host.reasons == [f"Secretum: purge for run {RUN_ID}"]


@pytest.mark.req("SR-06")
def test_confirmed_operation_goes_on() -> None:
    host, prompt = FakeHost(), io.StringIO()
    confirm_human("purge", RUN_ID, stdin=Terminal(f" {RUN_ID} \n"), prompt=prompt, host=host)
    assert RUN_ID in prompt.getvalue()
    assert len(host.reasons) == 1


@pytest.mark.req("SR-06")
def test_systems_without_local_authentication_refuse() -> None:
    assert UnsupportedHost().authenticate_user("x") is False
    if sys.platform != "darwin":  # the framework is absent: fail safe
        assert authenticate_device_owner("x", timeout=0.1) is False
