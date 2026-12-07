"""通用注册表：机器人、工具、运行方式、菜谱都按名字登记，共享代码只按名字查，不直接 import 具体实现。"""
from __future__ import annotations

from typing import Callable, Dict, Generic, Iterator, TypeVar

T = TypeVar("T")


class Registry(Generic[T]):
    def __init__(self, kind: str):
        self.kind = kind
        self._items: Dict[str, T] = {}

    def register(self, name: str, item: T, *, replace: bool = False) -> T:
        if not name:
            raise ValueError(f"{self.kind}: empty name")
        if name in self._items and not replace:
            raise KeyError(f"{self.kind} {name!r} already registered")
        self._items[name] = item
        return item

    def get(self, name: str) -> T:
        try:
            return self._items[name]
        except KeyError:
            known = ", ".join(sorted(self._items)) or "none"
            raise KeyError(f"unknown {self.kind} {name!r} (known: {known})") from None

    def __contains__(self, name: str) -> bool:
        return name in self._items

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self._items))

    def items(self):
        return sorted(self._items.items())

    def filter(self, pred: Callable[[T], bool]):
        return [v for _, v in self.items() if pred(v)]
