"""Heat fixture parsing real YAML and retaining stack lifecycle events.

Only static resource properties and literal outputs are represented. The
fixture does not evaluate intrinsic functions or deploy any infrastructure.
"""

from __future__ import annotations

from datetime import UTC, datetime

import yaml

from .cloud_records import FakeService


class FakeOrchestration(FakeService):
    def stacks(self):
        return self.select("stack")

    def find_stack(self, key):
        return self.lookup("stack", key)

    def _parse(self, template):
        self._check()
        document = yaml.safe_load(template)
        if not isinstance(document, dict) or "heat_template_version" not in document:
            raise ValueError("Expected a Heat template")
        return document

    def validate_template(self, *, template, environment):
        document = self._parse(template)
        return {
            "Description": document.get("description", ""),
            "Parameters": document.get("parameters", {}),
        }

    def _apply_template(self, stack, document):
        stack.description = document.get("description", "")
        stack.outputs = [
            {"output_key": key, "output_value": item["value"]}
            for key, item in document.get("outputs", {}).items()
        ]
        for resource in self.resources(stack.id):
            self.remove("resource", resource.id)
        for name, fields in document.get("resources", {}).items():
            self.add(
                "resource",
                stack=stack.id,
                name=name,
                resource_type=fields["type"],
                physical_resource_id=f"{stack.id}/{name}",
                attributes=fields.get("properties", {}),
            )

    def _transition(self, key, status):
        stack = self.update(
            "stack", key, status=status, status_reason=f"Stack {status}"
        )
        if status != "CREATE_COMPLETE":
            stack.updated_at = datetime.now(UTC)
        for resource in self.resources(key):
            resource.status = stack.status
            resource.status_reason = stack.status_reason
            self.add(
                "event",
                stack=key,
                resource_name=resource.name,
                resource_status=status,
                resource_status_reason=stack.status_reason,
                event_time=datetime.now(UTC),
            )
        return stack

    def create_stack(self, *, name, template, **fields):
        document = self._parse(template)
        item = self.add(
            "stack",
            name=name,
            template=template,
            created_at=datetime.now(UTC),
            updated_at=None,
            **fields,
        )
        self._apply_template(item, document)
        return self._transition(item.id, "CREATE_COMPLETE")

    def update_stack(self, key, **fields):
        document = self._parse(fields["template"]) if "template" in fields else None
        item = self.update("stack", key, **fields)
        if document:
            self._apply_template(item, document)
        self._transition(key, "UPDATE_COMPLETE")

    def delete_stack(self, key):
        self.remove("stack", key)
        for kind in ("resource", "event"):
            for child in self.select(kind, stack=key):
                self.remove(kind, child.id)

    def suspend_stack(self, key):
        self._transition(key, "SUSPEND_COMPLETE")

    def resume_stack(self, key):
        self._transition(key, "RESUME_COMPLETE")

    def resources(self, key):
        return self.select("resource", stack=key)

    def get_resource(self, key, name):
        return next(iter(self.select("resource", stack=key, name=name)), None)

    def events(self, key, resource_name):
        filters = {"resource_name": resource_name} if resource_name else {}
        return self.select("event", stack=key, **filters)

    def get_stack_template(self, key):
        return self._table("stack")[key].template
