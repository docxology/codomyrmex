# type: ignore
"""Core physical object management system.

This module provides the PhysicalObjectManager and related classes for managing
physical entities in the system.

Data models (enums, dataclasses) are defined in ``models.py`` and imported here
alongside the manager for a single module-level integration surface.
"""

import json
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from codomyrmex.logging_monitoring import get_logger

from .models import (
    EventType,
    MaterialProperties,
    MaterialType,
    ObjectEvent,
    ObjectStatus,
    ObjectType,
    PhysicalObject,
    SpatialIndex,
)

logger = get_logger(__name__)


class ObjectRegistry:
    """Registry for managing physical objects."""

    def __init__(self, spatial_grid_size: float = 10.0):
        """Init  .

        Args:        spatial_grid_size: Unique identifier.
        """
        self.objects: dict[str, PhysicalObject] = {}
        self._location_index: dict[tuple[int, int, int], set[str]] = {}
        self._object_cells: dict[str, tuple[int, int, int]] = {}
        self.spatial_index = SpatialIndex(grid_size=spatial_grid_size)
        self.event_handlers: dict[EventType, list[Callable[[ObjectEvent], None]]] = (
            defaultdict(list)
        )
        self.event_history: list[ObjectEvent] = []
        self.max_event_history = 10000
        self._lock = threading.RLock()  # Thread safety

    def register_object(self, obj: PhysicalObject) -> None:
        """Register a physical object."""
        with self._lock:
            self.objects[obj.id] = obj
            self._update_location_index(obj)

            # Emit created event
            self._emit_event(
                ObjectEvent(
                    event_type=EventType.CREATED,
                    object_id=obj.id,
                    data={
                        "object_type": obj.object_type.value,
                        "location": obj.location,
                    },
                )
            )

            logger.info("Registered physical object: %s", obj.id)

    def unregister_object(self, object_id: str) -> PhysicalObject | None:
        """Unregister a physical object."""
        with self._lock:
            obj = self.objects.pop(object_id, None)
            if obj is not None:
                self._remove_from_location_index(obj)
                self.spatial_index.remove_object(object_id)
                logger.info("Unregistered physical object: %s", object_id)
            return obj

    def get_object(self, object_id: str) -> PhysicalObject | None:
        """Get a physical object by ID."""
        return self.objects.get(object_id)

    def get_objects_by_type(self, object_type: ObjectType) -> list[PhysicalObject]:
        """Get all objects of a specific type."""
        result = []
        for obj in self.objects.values():
            if obj.object_type == object_type:
                result.append(obj)
        return result

    def get_objects_in_area(
        self, x: float, y: float, z: float, radius: float
    ) -> list[PhysicalObject]:
        """Get objects within a spherical area."""
        nearby_objects = []
        with self._lock:
            for grid_x in range(int(x - radius), int(x + radius) + 1):
                for grid_y in range(int(y - radius), int(y + radius) + 1):
                    for grid_z in range(int(z - radius), int(z + radius) + 1):
                        key = (grid_x, grid_y, grid_z)
                        for obj_id in self._location_index.get(key, ()):
                            obj = self.objects.get(obj_id)
                            if (
                                obj is not None
                                and obj.distance_to_point(x, y, z) <= radius
                            ):
                                nearby_objects.append(obj)
        return nearby_objects

    def get_objects_by_status(self, status: ObjectStatus) -> list[PhysicalObject]:
        """Get all objects with a specific status."""
        return [obj for obj in self.objects.values() if obj.status == status]

    def get_objects_by_property(
        self, property_key: str, property_value: Any
    ) -> list[PhysicalObject]:
        """Get objects with a specific property value."""
        return [
            obj
            for obj in self.objects.values()
            if property_key in obj.properties
            and obj.properties[property_key] == property_value
        ]

    def find_nearest_object(
        self, x: float, y: float, z: float, object_type: ObjectType | None = None
    ) -> PhysicalObject | None:
        """Find the nearest object to a point, optionally filtered by type."""
        min_distance = float("inf")
        nearest_object: PhysicalObject | None = None

        for obj in self.objects.values():
            if object_type is None or obj.object_type == object_type:
                distance = obj.distance_to_point(x, y, z)
                if distance < min_distance:
                    min_distance = distance
                    nearest_object = obj

        return nearest_object

    def check_collisions(
        self, collision_distance: float = 1.0
    ) -> list[tuple[PhysicalObject, PhysicalObject]]:
        """Find all object pairs that are within collision distance."""
        collisions: list[tuple[PhysicalObject, PhysicalObject]] = []
        objects_list = list(self.objects.values())

        for i, obj1 in enumerate(objects_list):
            for obj2 in objects_list[i + 1 :]:
                if obj1.distance_to(obj2) <= collision_distance:
                    collisions.append((obj1, obj2))

        return collisions

    def group_objects_by_distance(
        self, max_group_distance: float = 5.0
    ) -> list[list[PhysicalObject]]:
        """Group objects that are close to each other."""
        ungrouped: list[PhysicalObject] = list(self.objects.values())
        groups: list[list[PhysicalObject]] = []

        while ungrouped:
            # Start a new group with any remaining object
            current_obj = ungrouped.pop(0)
            current_group: list[PhysicalObject] = [current_obj]

            # Find all objects within distance of any object in current group
            changed = True
            while changed:
                changed = False
                to_remove = []

                for i, obj in enumerate(ungrouped):
                    for group_obj in current_group:
                        if obj.distance_to(group_obj) <= max_group_distance:
                            current_group.append(obj)
                            to_remove.append(i)
                            changed = True
                            break

                # Remove from ungrouped list (in reverse order to maintain indices)
                for i in reversed(to_remove):
                    ungrouped.pop(i)

            groups.append(current_group)

        return groups

    def _emit_event(self, event: ObjectEvent) -> None:
        """Emit an event to registered handlers."""
        self.event_history.append(event)

        # Limit event history size
        if len(self.event_history) > self.max_event_history:
            self.event_history = self.event_history[-self.max_event_history :]

        # Call event handlers
        for handler in self.event_handlers[event.event_type]:
            try:
                handler(event)
            except Exception as e:
                logger.error("Error in event handler: %s", e)

    def add_event_handler(
        self, event_type: EventType, handler: Callable[[ObjectEvent], None]
    ) -> None:
        """Add an event handler for a specific event type."""
        with self._lock:
            self.event_handlers[event_type].append(handler)

    def remove_event_handler(
        self, event_type: EventType, handler: Callable[[ObjectEvent], None]
    ) -> bool:
        """Remove an event handler."""
        with self._lock:
            try:
                self.event_handlers[event_type].remove(handler)
                return True
            except ValueError as e:
                logger.warning("Event handler not found for %s: %s", event_type, e)
                return False

    def get_events(
        self,
        event_type: EventType | None = None,
        object_id: str | None = None,
        since: float | None = None,
    ) -> list[ObjectEvent]:
        """Get events filtered by type, object ID, and/or timestamp."""
        events = self.event_history

        if event_type:
            events = [e for e in events if e.event_type == event_type]

        if object_id:
            events = [e for e in events if e.object_id == object_id]

        if since:
            events = [e for e in events if e.timestamp >= since]

        return events

    def get_objects_by_tags(
        self, tags: set[str], match_all: bool = True
    ) -> list[PhysicalObject]:
        """Get objects that have specific tags."""
        matching_objects = []

        for obj in self.objects.values():
            if match_all:
                if tags.issubset(obj.tags):
                    matching_objects.append(obj)
            elif obj.tags.intersection(tags):
                matching_objects.append(obj)

        return matching_objects

    def get_network_topology(self) -> dict[str, list[str]]:
        """Get network topology of connected objects."""
        topology = {}

        for obj_id, obj in self.objects.items():
            topology[obj_id] = list(obj.connections)

        return topology

    def find_path_through_network(
        self, start_id: str, end_id: str, max_hops: int = 10
    ) -> list[str] | None:
        """Find path between objects through network connections (BFS)."""
        if start_id not in self.objects or end_id not in self.objects:
            return None

        if start_id == end_id:
            return [start_id]

        visited: set[str] = set()
        queue: deque[tuple[str, list[str]]] = deque([(start_id, [start_id])])

        while queue:
            current_id, path = queue.popleft()

            if len(path) > max_hops:
                continue

            if current_id in visited:
                continue

            visited.add(current_id)
            current_obj = self.objects[current_id]

            for connected_id in current_obj.connections:
                if connected_id == end_id:
                    return [*path, connected_id]

                if connected_id not in visited and connected_id in self.objects:
                    queue.append((connected_id, [*path, connected_id]))

        return None

    def analyze_network_metrics(self) -> dict[str, Any]:
        """Analyze network topology metrics."""
        total_objects = len(self.objects)

        total_connections = 0
        for obj in self.objects.values():
            total_connections += len(obj.connections)

        # Calculate clustering coefficient and other metrics
        clustering_coefficients: list[float] = []
        degrees: list[int] = []

        for obj in self.objects.values():
            degree = len(obj.connections)
            degrees.append(degree)

            if degree < 2:
                clustering_coefficients.append(0.0)
                continue

            # Count triangles
            triangles = 0
            possible_triangles = degree * (degree - 1) // 2

            connections_list = list(obj.connections)
            for i, conn1 in enumerate(connections_list):
                for conn2 in connections_list[i + 1 :]:
                    if (
                        conn1 in self.objects
                        and conn2 in self.objects
                        and conn2 in self.objects[conn1].connections
                    ):
                        triangles += 1

            clustering_coeff = (
                triangles / possible_triangles if possible_triangles > 0 else 0.0
            )
            clustering_coefficients.append(clustering_coeff)

        return {
            "total_objects": total_objects,
            "total_connections": total_connections // 2,  # Assuming bidirectional
            "average_degree": sum(degrees) / len(degrees) if degrees else 0,
            "max_degree": max(degrees) if degrees else 0,
            "min_degree": min(degrees) if degrees else 0,
            "average_clustering": (
                sum(clustering_coefficients) / len(clustering_coefficients)
                if clustering_coefficients
                else 0
            ),
            "density": (
                (total_connections / 2) / (total_objects * (total_objects - 1) / 2)
                if total_objects > 1
                else 0
            ),
        }

    def _update_location_index(self, obj: PhysicalObject) -> None:
        """Move an ID in both indexes, including on replacement registration."""
        self._remove_from_location_index(obj)
        grid_key = tuple(int(value) for value in obj.location)
        self._location_index.setdefault(grid_key, set()).add(obj.id)
        self._object_cells[obj.id] = grid_key
        self.spatial_index.add_object(obj.id, *obj.location)

    def _remove_from_location_index(self, obj: PhysicalObject) -> None:
        """Use the indexed cell even if the object's location already changed."""
        grid_key = self._object_cells.pop(obj.id, None)
        if grid_key is not None:
            self._location_index[grid_key].discard(obj.id)
            if not self._location_index[grid_key]:
                del self._location_index[grid_key]

    def save_to_file(self, file_path: str | Path) -> None:
        """Save registry to file."""
        obj_list = []
        for obj in self.objects.values():
            obj_list.append(obj.to_dict())

        data = {
            "objects": obj_list,
            "metadata": {
                "total_objects": len(self.objects),
                "exported_at": time.time(),
            },
        }

        Path(file_path).write_text(json.dumps(data, indent=2))

    def load_from_file(self, file_path: str | Path) -> None:
        """Load registry from file."""
        if not Path(file_path).exists():
            return

        data = json.loads(Path(file_path).read_text())

        for obj_data in data.get("objects", []):
            obj = PhysicalObject(
                id=obj_data["id"],
                name=obj_data["name"],
                object_type=ObjectType(obj_data["object_type"]),
                location=tuple(obj_data["location"]),
                properties=obj_data.get("properties", {}),
                status=ObjectStatus(obj_data["status"]),
                created_at=obj_data["created_at"],
                last_updated=obj_data["last_updated"],
                material=MaterialType(
                    obj_data.get("material", MaterialType.UNKNOWN.value)
                ),
                mass=obj_data.get("mass", PhysicalObject.mass),
                volume=obj_data.get("volume", PhysicalObject.volume),
                temperature=obj_data.get("temperature", PhysicalObject.temperature),
                connections=set(obj_data.get("connections", [])),
                tags=set(obj_data.get("tags", [])),
                metadata=obj_data.get("metadata", {}),
            )
            self.register_object(obj)


class PhysicalObjectManager:
    """Main manager for physical object operations."""

    def __init__(self):
        self.registry = ObjectRegistry()
        self._active_simulations = set()

    def create_object(
        self,
        object_id: str,
        name: str,
        object_type: ObjectType,
        x: float,
        y: float,
        z: float,
        material: MaterialType = MaterialType.UNKNOWN,
        mass: float = 1.0,
        volume: float = 1.0,
        temperature: float = 293.15,
        **properties,
    ) -> PhysicalObject:
        """Create a new physical object."""
        obj = PhysicalObject(
            id=object_id,
            name=name,
            object_type=object_type,
            location=(x, y, z),
            properties=properties,
            material=material,
            mass=mass,
            volume=volume,
            temperature=temperature,
        )
        self.registry.register_object(obj)
        return obj

    def get_object_status(self, object_id: str) -> ObjectStatus | None:
        """Get the status of an object."""
        obj = self.registry.get_object(object_id)
        return obj.status if obj else None

    def update_object_location(
        self, object_id: str, x: float, y: float, z: float
    ) -> bool:
        """Update an object's location."""
        with self.registry._lock:
            obj = self.registry.get_object(object_id)
            if obj is None:
                return False
            obj.update_location(x, y, z)
            self.registry._update_location_index(obj)
            return True

    def get_nearby_objects(
        self, x: float, y: float, z: float, radius: float
    ) -> list[PhysicalObject]:
        """Get objects near a location."""
        return self.registry.get_objects_in_area(x, y, z, radius)

    def get_objects_by_type(self, object_type: ObjectType) -> list[PhysicalObject]:
        """Get all objects of a specific type."""
        return self.registry.get_objects_by_type(object_type)

    def save_state(self, file_path: str | Path) -> None:
        """Save the current state to file."""
        self.registry.save_to_file(file_path)

    def load_state(self, file_path: str | Path) -> None:
        """Load state from file."""
        self.registry.load_from_file(file_path)

    def get_statistics(self) -> dict[str, Any]:
        """Get statistics about managed objects."""
        objects_by_type = {}
        for obj_type in ObjectType:
            objects_by_type[obj_type.value] = len(
                self.registry.get_objects_by_type(obj_type)
            )

        objects_by_status = {}
        for obj in self.registry.objects.values():
            status = obj.status.value
            objects_by_status[status] = objects_by_status.get(status, 0) + 1

        return {
            "total_objects": len(self.registry.objects),
            "objects_by_type": objects_by_type,
            "objects_by_status": objects_by_status,
            "active_simulations": len(self._active_simulations),
        }

    def batch_update_status(
        self, object_ids: list[str], new_status: ObjectStatus
    ) -> int:
        """Update status for multiple objects. Returns number of objects updated."""
        updated_count = 0
        for obj_id in object_ids:
            obj = self.registry.get_object(obj_id)
            if obj:
                obj.update_status(new_status)
                updated_count += 1
        return updated_count

    def batch_move_objects(self, moves: dict[str, tuple[float, float, float]]) -> int:
        """Move multiple objects. Returns number of objects moved."""
        moved_count = 0
        for obj_id, (x, y, z) in moves.items():
            if self.update_object_location(obj_id, x, y, z):
                moved_count += 1
        return moved_count

    def find_path_between_objects(
        self, start_object_id: str, end_object_id: str, max_steps: int = 10
    ) -> list[PhysicalObject] | None:
        """Find a path between two objects using nearby objects as waypoints."""
        start_obj = self.registry.get_object(start_object_id)
        end_obj = self.registry.get_object(end_object_id)

        if not start_obj or not end_obj:
            return None

        # Simple greedy pathfinding
        path = [start_obj]
        current = start_obj

        for _ in range(max_steps):
            if current.distance_to(end_obj) <= 1.0:  # Close enough
                path.append(end_obj)
                return path

            # Find next waypoint - nearest object that's closer to destination
            nearby = self.get_nearby_objects(*current.location, 5.0)
            best_next = None
            best_distance_to_end = float("inf")

            for obj in nearby:
                if obj.id not in [p.id for p in path]:  # Avoid cycles
                    distance_to_end = obj.distance_to(end_obj)
                    if distance_to_end < best_distance_to_end:
                        best_distance_to_end = distance_to_end
                        best_next = obj

            if best_next:
                path.append(best_next)
                current = best_next
            else:
                break

        return None  # No path found

    def calculate_center_of_mass(
        self, object_ids: list[str] | None = None
    ) -> tuple[float, float, float]:
        """Calculate center of mass for specified objects or all objects."""
        if object_ids is None:
            objects = list(self.registry.objects.values())
        else:
            objects = [self.registry.get_object(obj_id) for obj_id in object_ids]
            objects = [obj for obj in objects if obj is not None]

        if not objects:
            return (0.0, 0.0, 0.0)

        total_mass = sum(obj.mass for obj in objects)
        if total_mass == 0:
            return tuple(
                sum(obj.location[i] for obj in objects) / len(objects) for i in range(3)
            )
        return tuple(
            sum(obj.location[i] * obj.mass for obj in objects) / total_mass
            for i in range(3)
        )

    def detect_object_clusters(
        self, cluster_radius: float = 3.0, min_cluster_size: int = 2
    ) -> list[list[PhysicalObject]]:
        """Detect clusters of objects within a specified radius."""
        groups = self.registry.group_objects_by_distance(cluster_radius)
        return [group for group in groups if len(group) >= min_cluster_size]

    def get_boundary_box(
        self, object_ids: list[str] | None = None
    ) -> dict[str, tuple[float, float]]:
        """Get the bounding box containing all or specified objects."""
        if object_ids is None:
            objects = list(self.registry.objects.values())
        else:
            objects = [self.registry.get_object(obj_id) for obj_id in object_ids]
            objects = [obj for obj in objects if obj is not None]

        if not objects:
            return {"x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 0.0)}

        x_coords = [obj.location[0] for obj in objects]
        y_coords = [obj.location[1] for obj in objects]
        z_coords = [obj.location[2] for obj in objects]

        return {
            "x": (min(x_coords), max(x_coords)),
            "y": (min(y_coords), max(y_coords)),
            "z": (min(z_coords), max(z_coords)),
        }


__all__ = [
    "EventType",
    "MaterialProperties",
    "MaterialType",
    "ObjectEvent",
    "ObjectRegistry",
    "ObjectStatus",
    "ObjectType",
    "PhysicalObject",
    "PhysicalObjectManager",
    "SpatialIndex",
]
# type: ignore
