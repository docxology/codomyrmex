# Identity - API Specification

## Introduction

A session belongs to the subject authenticated by the selected provider.
`Identity.login(user_id, credentials, ...)` records a failed attempt and returns
`None` when the provider cannot identify that user or the IDs disagree.

Custom session providers must implement `authenticate_subject(credentials)` to
verify the credential and return the authenticated user ID. The base method
returns `None` because a boolean `authenticate` result alone cannot identify
an account. For bearer logins, use `TokenProvider.create_token(user_id)` at
issuance. Tokens created without an owner remain valid for standalone
`authenticate` checks only.

## Endpoints / Functions / Interfaces

(Detail each API endpoint, function, or interface provided by this module. Use a consistent format.)

### Endpoint/Function 1: `example_function()`

- **Description**: (What this function does.)
- **Method**: (e.g., GET, POST, or N/A for library functions)
- **Path**: (e.g., `/api/module/resource` or N/A)
- **Parameters/Arguments**:
    - `param1` (type): Description of parameter.
    - `param2` (type, optional): Description of parameter. Default: `value`.
- **Request Body** (if applicable):

    ```json
    {
      "key": "value"
    }
    ```

- **Returns/Response**:
    - **Success (e.g., 200 OK)**:

        ```json
        {
          "data": "result"
        }
        ```

    - **Error (e.g., 4xx/5xx)**:

        ```json
        {
          "error": "description"
        }
        ```

- **Events Emitted** (if applicable):
    - `event_name`: Description of event and its payload.

### Endpoint/Function 2

## Data Models

(Define any common data structures or models used by the API.)

### Model: `ExampleModel`

- `field1` (type): Description.
- `field2` (type): Description.

## Authentication & Authorization

(Describe how API access is secured, if applicable.)

## Rate Limiting

(Specify any rate limits imposed on API usage.)

## Versioning

(Explain the API versioning strategy.)
