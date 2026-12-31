# Local cloud service contracts

Each [cloud test](../unit/cloud/README.md) owns its account, objects and
request state. The service returns explicit resource fields. Updates and
deletions affect subsequent reads. Lookups and filters respect the requested
user, project or resource scope. A closed service rejects subsequent operations.

The HTTP fixtures bind to IPv4 loopback and require the configured bearer
token. A request for a missing resource returns HTTP 404. The server shuts
down and its worker joins when the fixture exits. Coda document changes and
newsletter actions affect local state only.

Provider authentication, billing, asynchronous scheduling and delivery are
outside these fixtures. Use installed SDKs for their own object construction
and local signing behavior. See the [module inventory](README.md) and
[contributor guidance](AGENTS.md).
