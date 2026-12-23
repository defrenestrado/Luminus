"""Subconjunto minimo de pydantic v2 para o servidor movel.

Cobre apenas o que server/main.py usa: BaseModel com campos anotados, defaults
( inclusive mutaveis ), coercoes simples e model_dump(). Nada de validacao
pesada: o app ja envia JSON controlado.
"""

from __future__ import annotations

import copy
import types
import typing


def _coerce(value, annotation):
    if value is None:
        return None
    origin = typing.get_origin(annotation)
    if origin is typing.Union or origin is types.UnionType:
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        if not args:
            return value
        if len(args) == 1:
            return _coerce(value, args[0])
        for arg in args:
            try:
                return _coerce(value, arg)
            except (TypeError, ValueError):
                continue
        return value
    if annotation is typing.Any or annotation is None:
        return value
    if origin in (list, typing.List):
        if not isinstance(value, list):
            return list(value)
        args = typing.get_args(annotation)
        if args:
            return [_coerce(item, args[0]) for item in value]
        return value
    if origin in (dict, typing.Dict, typing.Mapping):
        if not isinstance(value, dict):
            return dict(value)
        args = typing.get_args(annotation)
        if len(args) == 2:
            return {
                _coerce(k, args[0]): _coerce(v, args[1])
                for k, v in value.items()
            }
        return value
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if isinstance(value, annotation):
            return value
        if isinstance(value, dict):
            return annotation(**value)
        return value
    if annotation is bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "on", "yes")
        return bool(value)
    if annotation is int:
        if isinstance(value, bool):
            return int(value)
        return int(value)
    if annotation is float:
        return float(value)
    if annotation is str:
        return value if isinstance(value, str) else str(value)
    if isinstance(annotation, type) and isinstance(value, annotation):
        return value
    return value


class BaseModel:
    def __init__(self, **data):
        annotations = {}
        for cls in reversed(type(self).__mro__):
            annotations.update(getattr(cls, "__annotations__", {}) or {})
        self.__dict__["_fields"] = list(annotations.keys())
        for name, annotation in annotations.items():
            if name in data:
                value = data[name]
            elif hasattr(type(self), name):
                value = getattr(type(self), name)
                if isinstance(value, (list, dict)):
                    value = copy.deepcopy(value)
            else:
                value = None
            self.__dict__[name] = _coerce(value, annotation)

    def model_dump(self):
        return {name: getattr(self, name) for name in self.__dict__.get("_fields", [])}

    def dict(self):
        return self.model_dump()

    def __repr__(self):
        return f"{type(self).__name__}({self.model_dump()!r})"
