"""Versioned form contract endpoints."""

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from ..contracts import get_schema, get_schemas

router = APIRouter(prefix="/v1/forms", tags=["forms"])


@router.get("")
def list_forms() -> dict[str, Any]:
    schemas = get_schemas()
    items = []
    for (template_id, version), schema in sorted(schemas.items()):
        items.append(
            {
                "template_id": template_id,
                "version": version,
                "title": schema["title"],
                "question_order": schema["x-question-order"],
                "required_fields": schema["required"],
                "field_count": len(schema["x-question-order"]),
                "schema": schema,
            }
        )
    return {"items": items, "total": len(items)}


@router.get("/{template_id}")
def get_form_schema(
    template_id: str,
    version: int = Query(default=1, ge=1),
) -> dict[str, Any]:
    schema = get_schema(template_id, version)
    if schema is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Form template {template_id!r} version {version} not found.",
        )
    return schema
