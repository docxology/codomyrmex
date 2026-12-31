"""
Unit tests for Infomaniak authentication module.

Tests cover:
- InfomaniakAuthError re-export from exceptions module
- InfomaniakCredentials dataclass and from_env factory
- InfomaniakS3Credentials dataclass and from_env factory
- to_openstack_auth() conversion
- S3Credentials defaults
- create_openstack_connection with the optional OpenStack SDK
- create_s3_client with the optional boto3 SDK
- Error paths for missing credentials and import failures

"""

import sys

import pytest


class TestInfomaniakAuthModule:
    """Comprehensive tests for the Infomaniak auth module."""

    # -----------------------------------------------------------------
    # InfomaniakAuthError re-export
    # -----------------------------------------------------------------

    def test_auth_error_reexported_from_auth_module(self):
        """InfomaniakAuthError is importable directly from auth.py."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakAuthError

        assert InfomaniakAuthError is not None

    def test_auth_error_is_subclass_of_cloud_error(self):
        """InfomaniakAuthError inherits from InfomaniakCloudError."""
        from codomyrmex.cloud.infomaniak.exceptions import (
            InfomaniakAuthError,
            InfomaniakCloudError,
        )

        assert issubclass(InfomaniakAuthError, InfomaniakCloudError)
        # Also verify it is raiseable with the expected attributes
        err = InfomaniakAuthError("auth failed", service="identity", operation="login")
        assert err.service == "identity"
        assert err.operation == "login"
        assert "auth failed" in str(err)

    def test_auth_error_same_class_in_auth_and_exceptions(self):
        """The re-exported InfomaniakAuthError is the exact same class object."""
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakAuthError as AuthFromAuth,
        )
        from codomyrmex.cloud.infomaniak.exceptions import (
            InfomaniakAuthError as AuthFromExceptions,
        )

        assert AuthFromAuth is AuthFromExceptions

    # -----------------------------------------------------------------
    # InfomaniakCredentials.from_env
    # -----------------------------------------------------------------

    def test_credentials_from_env_valid(self, infomaniak_openstack_env):
        """Credentials are correctly populated from valid environment variables."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        creds = InfomaniakCredentials.from_env()

        assert creds.application_credential_id == "test-cred-id"
        credential_secret = "test-cred-secret"  # pragma: allowlist secret
        assert creds.application_credential_secret == credential_secret
        assert creds.auth_url == "https://api.pub1.infomaniak.cloud/identity/v3/"
        assert creds.region == "dc3-a"

    def test_credentials_from_env_missing_raises(self, monkeypatch):
        """Missing required env vars raise InfomaniakAuthError."""
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakAuthError,
            InfomaniakCredentials,
        )

        monkeypatch.delenv("INFOMANIAK_APP_CREDENTIAL_ID", raising=False)
        monkeypatch.delenv("INFOMANIAK_APP_CREDENTIAL_SECRET", raising=False)
        with pytest.raises(
            InfomaniakAuthError, match="Missing required environment variables"
        ):
            InfomaniakCredentials.from_env()

    def test_credentials_from_env_defaults(self, monkeypatch):
        """Defaults are applied when optional env vars are absent."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        # Clear existing env vars and set only required ones
        for key in ("AUTH_URL", "REGION", "PROJECT_ID"):
            monkeypatch.delenv(f"INFOMANIAK_{key}", raising=False)
        monkeypatch.setenv("INFOMANIAK_APP_CREDENTIAL_ID", "id-only")
        monkeypatch.setenv("INFOMANIAK_APP_CREDENTIAL_SECRET", "secret-only")
        creds = InfomaniakCredentials.from_env()
        assert creds.auth_url == "https://api.pub1.infomaniak.cloud/identity/v3/"
        assert creds.region == "dc3-a"
        assert creds.project_id is None

    # -----------------------------------------------------------------
    # to_openstack_auth()
    # -----------------------------------------------------------------

    def test_to_openstack_auth_returns_correct_dict(self):
        """to_openstack_auth() produces the expected auth dict for the SDK."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        creds = InfomaniakCredentials(
            application_credential_id="my-id",
            application_credential_secret="my-secret",  # pragma: allowlist secret
            auth_url="https://custom.api/identity/v3/",
        )

        auth_dict = creds.to_openstack_auth()

        assert auth_dict == {
            "auth_url": "https://custom.api/identity/v3/",
            "application_credential_id": "my-id",
            "application_credential_secret": "my-secret",  # pragma: allowlist secret
        }

    # -----------------------------------------------------------------
    # InfomaniakS3Credentials.from_env
    # -----------------------------------------------------------------

    def test_s3_credentials_from_env_valid(self, infomaniak_s3_env):
        """S3 credentials are correctly populated from valid environment variables."""
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakS3Credentials,
        )

        creds = InfomaniakS3Credentials.from_env()

        assert creds.access_key == "test-s3-access"
        assert creds.secret_key == "test-s3-secret"  # pragma: allowlist secret
        assert creds.endpoint_url == "https://s3.pub1.infomaniak.cloud/"

    def test_s3_credentials_from_env_missing_raises(self, monkeypatch):
        """Missing required S3 env vars raise InfomaniakAuthError."""
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakAuthError,
            InfomaniakS3Credentials,
        )

        monkeypatch.delenv("INFOMANIAK_S3_ACCESS_KEY", raising=False)
        monkeypatch.delenv("INFOMANIAK_S3_SECRET_KEY", raising=False)
        with pytest.raises(
            InfomaniakAuthError, match="Missing required environment variables"
        ):
            InfomaniakS3Credentials.from_env()

    def test_s3_credentials_defaults(self):
        """S3 credentials use correct defaults for endpoint and region."""
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakS3Credentials,
        )

        creds = InfomaniakS3Credentials(
            access_key="ak",
            secret_key="sk",  # pragma: allowlist secret
        )

        assert creds.endpoint_url == "https://s3.pub1.infomaniak.cloud/"
        assert creds.region == "us-east-1"


# =========================================================================


class TestAuthFunctions:
    """Tests for create_openstack_connection and create_s3_client."""

    def test_create_openstack_connection_import_error(self, monkeypatch):
        from codomyrmex.cloud.infomaniak.auth import create_openstack_connection

        monkeypatch.setitem(sys.modules, "openstack", None)
        with pytest.raises(ImportError, match="openstacksdk is required"):
            create_openstack_connection()

    def test_create_openstack_connection_auth_failure(self):
        """Invalid connection options retain the underlying SDK call error."""
        pytest.importorskip("openstack")
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakAuthError,
            InfomaniakCredentials,
            create_openstack_connection,
        )

        credentials = InfomaniakCredentials("project-id", "example")
        with pytest.raises(InfomaniakAuthError, match="Authentication failed") as exc:
            create_openstack_connection(credentials, region_name="duplicate")
        assert isinstance(exc.value.__cause__, TypeError)

    def test_create_openstack_connection_success(self, monkeypatch):
        """Construct a real, lazy SDK connection without authenticating."""
        pytest.importorskip("openstack")
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakCredentials,
            create_openstack_connection,
        )

        monkeypatch.delenv("OS_CLOUD", raising=False)
        credentials = InfomaniakCredentials(
            "local-id", "example", auth_url="http://127.0.0.1/identity/v3/"
        )
        connection = create_openstack_connection(
            credentials, load_yaml_config=False, load_envvars=False
        )
        try:
            assert connection.config.region_name == credentials.region
            assert connection.config.auth["auth_url"] == credentials.auth_url
            assert connection.config.auth["application_credential_id"] == "local-id"
        finally:
            connection.close()

    def test_create_s3_client_import_error(self, monkeypatch):
        from codomyrmex.cloud.infomaniak.auth import create_s3_client

        monkeypatch.setitem(sys.modules, "boto3", None)
        with pytest.raises(ImportError, match="boto3 is required"):
            create_s3_client()

    def test_create_s3_client_success(self):
        """Inspect the real configured client without sending a request."""
        pytest.importorskip("boto3")
        from codomyrmex.cloud.infomaniak.auth import (
            InfomaniakS3Credentials,
            create_s3_client,
        )

        credentials = InfomaniakS3Credentials(
            "local-id", "example", endpoint_url="http://127.0.0.1"
        )
        client = create_s3_client(credentials)
        try:
            assert client.meta.service_model.service_name == "s3"
            assert client.meta.endpoint_url == credentials.endpoint_url
            assert client.meta.region_name == credentials.region
        finally:
            client.close()

    def test_credentials_to_openstack_auth(self):
        """InfomaniakCredentials.to_openstack_auth returns correct dict."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        creds = InfomaniakCredentials(
            application_credential_id="id-123",
            application_credential_secret="secret-456",  # pragma: allowlist secret
            auth_url="https://custom.url/identity/v3/",
        )
        auth = creds.to_openstack_auth()

        assert auth["auth_url"] == "https://custom.url/identity/v3/"
        assert auth["application_credential_id"] == "id-123"
        credential_secret = "secret-456"  # pragma: allowlist secret
        assert auth["application_credential_secret"] == credential_secret
        assert len(auth) == 3

    def test_credentials_metadata_field(self):
        """InfomaniakCredentials supports metadata dict."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        creds = InfomaniakCredentials(
            application_credential_id="id",
            application_credential_secret="secret",  # pragma: allowlist secret
            metadata={"env": "prod"},
        )
        assert creds.metadata == {"env": "prod"}

    def test_credentials_default_metadata_empty(self):
        """InfomaniakCredentials metadata defaults to empty dict."""
        from codomyrmex.cloud.infomaniak.auth import InfomaniakCredentials

        creds = InfomaniakCredentials(
            application_credential_id="id",
            application_credential_secret="secret",  # pragma: allowlist secret
        )
        assert creds.metadata == {}

    def test_auth_constants(self):
        """Auth module defines correct default constants."""
        from codomyrmex.cloud.infomaniak.auth import (
            DEFAULT_AUTH_URL,
            DEFAULT_S3_ENDPOINT,
            DEFAULT_S3_REGION,
        )

        assert DEFAULT_AUTH_URL == "https://api.pub1.infomaniak.cloud/identity/v3/"
        assert DEFAULT_S3_ENDPOINT == "https://s3.pub1.infomaniak.cloud/"
        assert DEFAULT_S3_REGION == "us-east-1"
