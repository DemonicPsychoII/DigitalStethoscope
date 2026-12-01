"""Deterministic UUIDs, so that schematic symbols and PCB footprints stay linked across regenerations."""

import uuid

NAMESPACE = uuid.UUID("5d0f7a52-8a54-4f1e-9d3e-3f6b8f1c2a10")


def make(kind: str, name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{kind}:{name}"))


ROOT = make("sheet", "root")


def sheet(name: str) -> str:
    return make("sheet", name)


def symbol(reference: str) -> str:
    return make("symbol", reference)
