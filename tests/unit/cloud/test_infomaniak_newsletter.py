"""Newsletter client contract tests with an isolated loopback JSON service."""

import pytest
from tests._fakes.cloud_http import FakeNewsletter, serve

from codomyrmex.cloud.infomaniak.base import InfomaniakRESTBase
from codomyrmex.cloud.infomaniak.newsletter import InfomaniakNewsletterClient


@pytest.fixture
def api():
    return FakeNewsletter()


@pytest.fixture
def client(api):
    with (
        serve(api) as endpoint,
        InfomaniakNewsletterClient.from_credentials(
            token=api.token, newsletter_id=api.newsletter_id, base_url=endpoint + "/"
        ) as newsletter,
    ):
        newsletter._session.trust_env = False
        yield newsletter


@pytest.fixture
def audience(client):
    return client.create_mailing_list("Subscribers")["id"]


@pytest.fixture
def campaign(client, audience):
    return client.create_campaign(
        subject="New",
        sender_email="news@example.org",
        sender_name="Editor",
        content_html="<p>Hi</p>",
        mailing_list_id=audience,
    )


@pytest.fixture
def contact(client, audience):
    client.import_contacts(audience, [{"email": "reader@example.org"}])
    return client.get_list_contacts(audience)[0]


def test_from_credentials(client, api):
    assert client._newsletter_id == api.newsletter_id
    assert client._token == api.token


def test_from_env(monkeypatch):
    monkeypatch.setenv("INFOMANIAK_NEWSLETTER_TOKEN", "local")
    monkeypatch.setenv("INFOMANIAK_NEWSLETTER_ID", "env-id")
    with InfomaniakNewsletterClient.from_env() as newsletter:
        assert newsletter._newsletter_id == "env-id"
        assert newsletter._token == "local"


@pytest.mark.parametrize("missing", ["TOKEN", "ID"])
def test_from_env_missing(monkeypatch, missing):
    monkeypatch.setenv("INFOMANIAK_NEWSLETTER_TOKEN", "local")
    monkeypatch.setenv("INFOMANIAK_NEWSLETTER_ID", "env-id")
    monkeypatch.delenv("INFOMANIAK_NEWSLETTER_" + missing)
    with pytest.raises(ValueError, match="Missing required environment variables"):
        InfomaniakNewsletterClient.from_env()


def test_auth_header_set(client, api):
    assert client._session.headers["Authorization"] == f"Bearer {api.token}"
    assert client._session.headers["Content-Type"] == "application/json"


def test_context_manager(client):
    assert client.__enter__() is client
    assert client.__exit__(None, None, None) is False


def test_inherits_rest_base(client):
    assert isinstance(client, InfomaniakRESTBase)


def test_service_name_is_newsletter(client):
    assert client._service_name == "newsletter"


def test_base_url_trailing_slash_stripped(client, api):
    assert not client._base_url.endswith("/")
    assert (
        client._url("credits")
        == f"{client._base_url}/1/newsletters/{api.newsletter_id}/credits"
    )


def test_validate_connection(client):
    assert client.validate_connection() is True


def test_create_campaign(campaign, audience):
    assert campaign == {
        "id": campaign["id"],
        "subject": "New",
        "sender_email": "news@example.org",
        "sender_name": "Editor",
        "content": "<p>Hi</p>",
        "mailing_list_id": audience,
    }


def test_get_campaign(client, campaign):
    assert client.get_campaign(campaign["id"]) == campaign
    assert client.get_campaign("unknown") is None


def test_update_campaign(client, campaign):
    key = campaign["id"]
    updated = client.update_campaign(key, subject="Revised")
    assert updated == {**campaign, "subject": "Revised"}
    assert client.get_campaign(key) == updated


def test_delete_campaign(client, campaign):
    assert client.delete_campaign(campaign["id"]) is True
    assert client.list_campaigns() == []
    assert client.delete_campaign(campaign["id"]) is False


def test_send_test(client, campaign):
    key = campaign["id"]
    assert client.send_test(key, "test@example.org")
    assert client.get_campaign(key)["test_email"] == "test@example.org"


def test_schedule_campaign(client, campaign):
    when = "2026-03-01T10:00:00Z"
    assert client.schedule_campaign(campaign["id"], when)
    assert client.get_campaign(campaign["id"])["send_at"] == when


def test_unschedule_campaign(client, campaign):
    key = campaign["id"]
    assert client.schedule_campaign(key, "2026-03-01T10:00:00Z")
    assert client.unschedule_campaign(key)
    assert "send_at" not in client.get_campaign(key)


def test_send_campaign(client, campaign, contact):
    credits = client.get_credits()["remaining"]
    assert client.send_campaign(campaign["id"])
    assert client.get_credits()["remaining"] == credits - 1


def test_get_campaign_statistics(client, campaign, contact):
    key = campaign["id"]
    assert client.get_campaign_statistics(key) == {"sent": 0}
    assert client.send_campaign(key)
    assert client.get_campaign_statistics(key) == {"sent": 1}


@pytest.mark.parametrize("key", [None, "data", "items"])
def test_list_campaigns(client, campaign, api, key):
    api.list_key = key
    assert client.list_campaigns() == [campaign]


@pytest.mark.parametrize("key", [None, "data", "items"])
def test_list_mailing_lists(client, audience, api, key):
    api.list_key = key
    assert client.list_mailing_lists() == [{"id": audience, "name": "Subscribers"}]


def test_get_mailing_list(client, audience):
    assert client.get_mailing_list(audience)["name"] == "Subscribers"
    assert client.get_mailing_list("unknown") is None


def test_create_mailing_list(client, audience):
    second = client.create_mailing_list("Readers")
    assert second["name"] == "Readers"
    assert second["id"] != audience


def test_update_mailing_list(client, audience):
    changed = client.update_mailing_list(audience, name="Revised")
    assert changed["name"] == "Revised"
    assert client.get_mailing_list(audience) == changed


def test_delete_mailing_list(client, audience):
    assert client.delete_mailing_list(audience)
    assert client.get_mailing_list(audience) is None


def test_get_list_contacts_empty(client, audience):
    assert client.get_list_contacts(audience) == []


@pytest.mark.parametrize("key", [None, "data", "items"])
def test_get_list_contacts(client, audience, contact, api, key):
    api.list_key = key
    assert client.get_list_contacts(audience) == [contact]
    assert contact["email"] == "reader@example.org"


def test_import_contacts(client, audience):
    contacts = [{"email": f"user{i}@example.org"} for i in range(3)]
    assert client.import_contacts(audience, contacts)["task_id"]
    assert [entry["email"] for entry in client.get_list_contacts(audience)] == [
        entry["email"] for entry in contacts
    ]


def test_get_task_status(client, audience):
    result = client.import_contacts(audience, [{"email": "user@example.org"}])
    assert client.get_task_status(result["task_id"]) == {"imported": 1}


def test_manage_contact_invalid_action(client, audience, contact):
    with pytest.raises(ValueError, match="Invalid action"):
        client.manage_contact(audience, contact["id"], "delete")
    assert client.get_list_contacts(audience) == [contact]


def test_manage_contact_subscribe(client, contact):
    second = client.create_mailing_list("Other")["id"]
    assert client.manage_contact(second, contact["id"], "subscribe")
    assert client.get_list_contacts(second) == [contact]


def test_manage_contact_unsubscribe(client, audience, contact):
    assert client.manage_contact(audience, contact["id"], "unsubscribe")
    assert client.get_list_contacts(audience) == []
    assert client.get_contact(contact["id"]) == contact


def test_get_contact(client, contact):
    assert client.get_contact(contact["id"]) == contact


def test_update_contact(client, contact):
    changed = client.update_contact(contact["id"], name="Reader")
    assert changed == {**contact, "name": "Reader"}
    assert client.get_contact(contact["id"]) == changed


def test_delete_contact(client, audience, contact):
    assert client.delete_contact(contact["id"])
    assert client.get_contact(contact["id"]) is None
    assert client.get_list_contacts(audience) == []


@pytest.mark.parametrize("use_envelope", [True, False])
def test_get_credits(client, api, use_envelope):
    api.envelope = use_envelope
    assert client.get_credits() == {"remaining": api.credits}


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("get_campaign", ("unknown",), None),
        ("send_campaign", ("unknown",), False),
        ("delete_campaign", ("unknown",), False),
        ("update_campaign", ("unknown",), None),
        ("list_campaigns", (), []),
        ("list_mailing_lists", (), []),
        ("get_list_contacts", ("unknown",), []),
        ("validate_connection", (), False),
    ],
)
def test_unauthorized_requests_fail_closed(client, api, method, args, expected):
    api.token = "revoked"
    assert getattr(client, method)(*args) == expected
