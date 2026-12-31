"""Keystone resource, credential and role scoping through the real client."""

import pytest

from codomyrmex.cloud.infomaniak.identity.client import InfomaniakIdentityClient


@pytest.fixture
def client(account):
    return InfomaniakIdentityClient(account)


@pytest.fixture
def application(client):
    return client.create_application_credential(
        "automation",
        description="Deployment",
        expires_at="2027-01-01",
        roles=["member"],
        unrestricted=False,
    )


def test_current_user(client, account):
    assert client.get_current_user() == {
        "id": account.current_user_id,
        "name": "Owner",
        "email": None,
        "domain_id": "local",
        "is_enabled": True,
    }


def test_get_user(client, account):
    other = account.identity.add(
        "user", name="User", email="user@example.org", domain_id="other"
    )
    assert client.get_user(other.id) == {
        "id": other.id,
        "name": other.name,
        "email": other.email,
        "domain_id": "other",
    }
    assert client.get_user("unknown") is None


def test_list_projects(client, account):
    second = account.identity.add(
        "project",
        name="Archive",
        domain_id="local",
        is_enabled=False,
        description="Archived",
    )
    projects = client.list_projects()
    assert [p["id"] for p in projects] == [account.current_project_id, second.id]
    assert projects[1] == vars(second)


def test_get_current_project(client, account):
    assert client.get_current_project() == {
        "id": account.current_project_id,
        "name": "Default",
        "description": "Local project",
    }
    account.current_project_id = "unknown"
    assert client.get_current_project() == {}


def test_create_application_credential(client, account, application):
    assert application["name"] == "automation"
    assert application["secret"]
    assert application["expires_at"] == "2027-01-01"
    stored = account.identity.get_application_credential(
        user=account.current_user_id,
        application_credential=application["id"],
    )
    assert not stored.unrestricted
    assert not hasattr(stored, "secret")
    assert client.create_application_credential("automation") is None


def test_list_application_credentials(client, application):
    assert client.list_application_credentials() == [
        {
            "id": application["id"],
            "name": "automation",
            "description": "Deployment",
            "roles": ["member"],
            "expires_at": "2027-01-01",
        }
    ]


def test_application_defaults(client):
    item = client.create_application_credential("minimal")
    assert item["expires_at"] is None
    assert client.list_application_credentials()[0]["roles"] == []
    assert client.get_application_credential(item["id"])["description"] is None


def test_get_application_credential(client, application):
    assert client.get_application_credential(application["id"]) == {
        "id": application["id"],
        "name": "automation",
        "description": "Deployment",
        "expires_at": "2027-01-01",
    }


def test_credentials_are_user_scoped(client, account, application):
    account.current_user_id = account.identity.add("user", name="Other").id
    assert client.list_application_credentials() == []
    assert client.get_application_credential(application["id"]) is None
    assert not client.delete_application_credential(application["id"])


def test_delete_application_credential(client, application):
    assert client.delete_application_credential(application["id"])
    assert client.list_application_credentials() == []
    assert not client.delete_application_credential(application["id"])


def test_list_roles(client, account):
    role = account.identity.add("role", name="member", description="Project member")
    assert client.list_roles() == [vars(role)]


@pytest.mark.parametrize("explicit", [True, False])
def test_list_user_roles(client, account, explicit):
    project = "second" if explicit else account.current_project_id
    role = account.identity.add("role", name="member", description="Project member")
    for user, project_id, role_id in [
        (account.current_user_id, project, role.id),
        ("other-user", project, role.id),
        (account.current_user_id, "other-project", role.id),
        (account.current_user_id, project, "deleted-role"),
    ]:
        account.identity.add(
            "assignment", user=user, project=project_id, role={"id": role_id}
        )
    assert client.list_user_roles(project if explicit else None) == [
        {"id": role.id, "name": "member"}
    ]


@pytest.mark.parametrize("project", [None, "second-project"])
def test_create_ec2_credentials(client, account, project):
    item = client.create_ec2_credentials(project)
    assert item["project_id"] == (project or account.current_project_id)
    assert item["access"] and item["secret"]
    assert item["secret"] != item["access"]


def test_list_ec2_credentials_filters_by_type(client, account):
    item = client.create_ec2_credentials()
    account.identity.add("credential", user_id=account.current_user_id, type="other")
    account.identity.add("credential", user_id="other", type="ec2")
    assert client.list_ec2_credentials() == [
        {
            "id": item["id"],
            "access": item["access"],
            "project_id": account.current_project_id,
        }
    ]


def test_delete_ec2_credentials(client):
    item = client.create_ec2_credentials()
    assert client.delete_ec2_credentials(item["id"])
    assert client.list_ec2_credentials() == []
    assert not client.delete_ec2_credentials(item["id"])


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("get_current_user", (), {}),
        ("get_user", ("u",), None),
        ("list_projects", (), []),
        ("get_current_project", (), {}),
        ("list_application_credentials", (), []),
        ("create_application_credential", ("automation",), None),
        ("get_application_credential", ("id",), None),
        ("delete_application_credential", ("id",), False),
        ("list_roles", (), []),
        ("list_user_roles", (), []),
        ("list_ec2_credentials", (), []),
        ("create_ec2_credentials", (), None),
        ("delete_ec2_credentials", ("id",), False),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
