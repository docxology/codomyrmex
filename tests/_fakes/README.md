<!-- readme: curated -->

# External cloud service fixtures

Use a fresh account per test. These implementations preserve the provider
interfaces exercised by the production clients without live cloud accounts.
They do not establish conformance with a deployed provider.

| Module | Contract under test |
| --- | --- |
| [cloud_records.py](cloud_records.py) | Resource IDs, exact filters, updates, deletion and offline errors |
| [cloud_openstack.py](cloud_openstack.py) | Account lifetime, identity scope, DNS zones and records |
| [cloud_compute.py](cloud_compute.py) | Server transitions, image lookup, volume attachments and copies |
| [cloud_network.py](cloud_network.py) | Subnets, routers, floating IPs and load balancer relationships |
| [cloud_storage.py](cloud_storage.py) | Object bytes, file transfers, metadata, page and batch limits |
| [cloud_orchestration.py](cloud_orchestration.py) | Static Heat templates, resources and lifecycle events |
| [cloud_http.py](cloud_http.py) | Coda and newsletter JSON over ephemeral loopback HTTP |

Authentication and signing tests use optional installed SDKs in offline mode.
The HTTP sessions ignore proxy settings. The local cloud services omit remote
delivery, credentials, billing, provider scheduling and eventual consistency.
Assert state through the real client, including negative and isolation cases.
See the [unit test policy](../unit/SPEC.md) and [cloud tests](../unit/cloud/README.md).

See [contributor guidance](AGENTS.md) and the [fixture specification](SPEC.md).
