from fastapi import APIRouter, Query, Response

from app.api.deps import AdminUser, DbSession
from app.schemas.common import Page
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=Page[ProductRead], summary="Browse the catalogue (public)")
def list_products(
    db: DbSession,
    q: str | None = Query(default=None, max_length=100, description="Search name or SKU"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    items, total = product_service.list_products(db, q=q, limit=limit, offset=offset)
    return Page[ProductRead](
        items=[ProductRead.model_validate(i) for i in items], total=total, limit=limit, offset=offset
    )


@router.get("/{product_id}", response_model=ProductRead, summary="Get one product (public)")
def get_product(product_id: int, db: DbSession):
    return product_service.get_product(db, product_id)


@router.post("", response_model=ProductRead, status_code=201, summary="Create a product (admin)")
def create_product(payload: ProductCreate, db: DbSession, _admin: AdminUser):
    return product_service.create_product(db, payload)


@router.patch("/{product_id}", response_model=ProductRead, summary="Update a product (admin)")
def update_product(product_id: int, payload: ProductUpdate, db: DbSession, _admin: AdminUser):
    return product_service.update_product(db, product_id, payload)


@router.delete("/{product_id}", status_code=204, summary="Deactivate a product (admin)")
def delete_product(product_id: int, db: DbSession, _admin: AdminUser):
    product_service.deactivate_product(db, product_id)
    return Response(status_code=204)
