"""Heat client tests with parsed templates, resources, outputs and events."""

import pytest

from codomyrmex.cloud.infomaniak.orchestration.client import InfomaniakHeatClient

TEMPLATE = """heat_template_version: 2021-04-16
description: Application
parameters:
  image: {type: string}
resources:
  server:
    type: OS::Nova::Server
  network:
    type: OS::Neutron::Net
    properties: {admin_state_up: true}
outputs:
  port: {value: 8080}
  name: {value: web}
"""
EMPTY = "heat_template_version: 2021-04-16"


@pytest.fixture
def client(account):
    return InfomaniakHeatClient(account)


@pytest.fixture
def stack(client):
    return client.create_stack("application", TEMPLATE, parameters={"image": "Linux"})[
        "id"
    ]


def test_list_stacks(client, stack):
    listed = client.list_stacks()
    assert len(listed) == 1
    assert listed[0]["creation_time"]
    assert listed[0]["id"] == stack
    assert listed[0]["name"] == "application"
    assert listed[0]["status"] == "CREATE_COMPLETE"
    assert listed[0]["status_reason"] == "Stack CREATE_COMPLETE"


def test_get_stack(client, stack):
    result = client.get_stack(stack)
    assert result["description"] == "Application"
    assert result["parameters"] == {"image": "Linux"}
    assert result["outputs"] == [
        {"output_key": "port", "output_value": 8080},
        {"output_key": "name", "output_value": "web"},
    ]
    assert result["updated_time"] is None
    assert result["creation_time"] == client.list_stacks()[0]["creation_time"]
    assert client.get_stack("unknown") is None


@pytest.mark.parametrize("rollback", [True, False])
def test_create_stack(client, account, rollback):
    env = {"parameter_defaults": {"image": "Linux"}}
    created = client.create_stack(
        "app",
        TEMPLATE,
        environment=env,
        timeout_mins=45,
        disable_rollback=rollback,
    )
    assert created["name"] == "app"
    item = account.orchestration.find_stack(created["id"])
    assert item.environment == env
    assert item.timeout_mins == 45
    assert item.disable_rollback is rollback
    assert client.get_stack(created["id"])["parameters"] == {}


def test_create_stack_from_file(client, tmp_path):
    path = tmp_path / "template.yaml"
    path.write_text(TEMPLATE, encoding="utf-8")
    result = client.create_stack_from_file(
        "from-file", str(path), parameters={"image": "Linux"}
    )
    assert client.get_stack_template(result["id"]) == TEMPLATE
    assert client.get_stack(result["id"])["parameters"] == {"image": "Linux"}


def test_missing_template_file(client, tmp_path):
    assert client.create_stack_from_file("missing", str(tmp_path / "absent")) is None
    assert client.list_stacks() == []


def test_update_stack(client, stack, account):
    env = {"resource_registry": {}}
    assert client.update_stack(
        stack, template=EMPTY, parameters={"image": "Updated"}, environment=env
    )
    assert client.get_stack_template(stack) == EMPTY
    assert client.get_stack(stack)["parameters"] == {"image": "Updated"}
    assert client.get_stack(stack)["updated_time"]
    assert account.orchestration.find_stack(stack).environment == env
    assert client.list_stack_resources(stack) == []


def test_update_stack_retains_unspecified_fields(client, stack):
    assert client.update_stack(stack, parameters={"image": "Next"})
    assert client.get_stack_template(stack) == TEMPLATE


def test_delete_stack(client, stack):
    assert client.delete_stack(stack)
    assert client.list_stacks() == []
    assert client.list_stack_resources(stack) == []
    assert not client.delete_stack(stack)


def test_suspend_stack(client, stack):
    assert client.suspend_stack(stack)
    assert client.get_stack(stack)["status"] == "SUSPEND_COMPLETE"


def test_resume_stack(client, stack):
    assert client.suspend_stack(stack)
    assert client.resume_stack(stack)
    assert client.get_stack(stack)["status"] == "RESUME_COMPLETE"


def test_list_stack_resources(client, stack):
    resources = client.list_stack_resources(stack)
    assert [resource["name"] for resource in resources] == ["server", "network"]
    assert resources[0] == {
        "name": "server",
        "resource_type": "OS::Nova::Server",
        "status": "CREATE_COMPLETE",
        "status_reason": "Stack CREATE_COMPLETE",
        "physical_resource_id": f"{stack}/server",
    }


def test_get_stack_resource(client, stack):
    result = client.get_stack_resource(stack, "network")
    assert result == {
        "name": "network",
        "resource_type": "OS::Neutron::Net",
        "status": "CREATE_COMPLETE",
        "physical_resource_id": f"{stack}/network",
        "attributes": {"admin_state_up": True},
    }
    assert client.get_stack_resource(stack, "absent") is None


def test_list_stack_events(client, stack):
    events = client.list_stack_events(stack)
    assert [event["resource_name"] for event in events] == ["server", "network"]
    assert len({event["id"] for event in events}) == 2
    assert events[0]["event_time"]
    assert events[0]["resource_status_reason"] == "Stack CREATE_COMPLETE"


def test_stack_event_filter(client, stack):
    assert client.suspend_stack(stack)
    events = client.list_stack_events(stack, resource_name="server")
    assert [e["resource_status"] for e in events] == [
        "CREATE_COMPLETE",
        "SUSPEND_COMPLETE",
    ]
    assert {e["resource_name"] for e in events} == {"server"}


def test_validate_template(client):
    assert client.validate_template(
        TEMPLATE, environment={"resource_registry": {}}
    ) == {
        "valid": True,
        "description": "Application",
        "parameters": {"image": {"type": "string"}},
    }


@pytest.mark.parametrize(
    "invalid", ["bad", "not: valid: yaml", "description: missing version"]
)
def test_invalid_template(client, invalid):
    result = client.validate_template(invalid)
    assert result["valid"] is False
    assert result["error"]
    assert client.create_stack("invalid", invalid) is None
    assert client.list_stacks() == []


def test_get_stack_template(client, stack):
    assert client.get_stack_template(stack) == TEMPLATE
    assert client.get_stack_template("missing") is None


def test_get_stack_outputs(client, stack):
    assert client.get_stack_outputs(stack) == {"port": 8080, "name": "web"}
    assert client.get_stack_outputs("missing") == {}
    other = client.create_stack("minimal", EMPTY)
    assert client.get_stack_outputs(other["id"]) == {}


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_stacks", (), []),
        ("get_stack", ("s",), None),
        ("create_stack", ("app", TEMPLATE), None),
        ("update_stack", ("s",), False),
        ("delete_stack", ("s",), False),
        ("suspend_stack", ("s",), False),
        ("resume_stack", ("s",), False),
        ("list_stack_resources", ("s",), []),
        ("get_stack_resource", ("s", "name"), None),
        ("list_stack_events", ("s",), []),
        (
            "validate_template",
            (TEMPLATE,),
            {"valid": False, "error": "Service unavailable"},
        ),
        ("get_stack_template", ("s",), None),
        ("get_stack_outputs", ("s",), {}),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
