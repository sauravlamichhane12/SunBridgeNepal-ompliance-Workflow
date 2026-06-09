from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, TypeVar

T = TypeVar("T", bound="BaseSchema")


@dataclass
class BaseSchema:
    def model_dump(self) -> dict[str, Any]:
        return asdict(self)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()

    @classmethod
    def model_validate(cls: type[T], data: Any) -> T:
        if isinstance(data, cls):
            return data
        if not isinstance(data, dict):
            raise TypeError(f"Expected dict for {cls.__name__}, got {type(data).__name__}")
        allowed = {field.name for field in fields(cls)}
        payload = {key: value for key, value in data.items() if key in allowed}
        return cls(**payload)  # type: ignore[arg-type]

