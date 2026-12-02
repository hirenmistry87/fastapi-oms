from fastapi import APIRouter, Query

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models import OrderStatus
from app.schemas.common import Page
from app.schemas.order import OrderCreate, OrderRead, OrderStatusUpdate
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderRead, status_code=201, summary="Place an order")
def create_order(payload: OrderCreate, db: DbSession, user: CurrentUser):
    return order_service.create_order(db, user, payload)


@router.get("", response_model=Page[OrderRead], summary="List my orders (admins see all)")
def list_orders(
    db: DbSession,
    user: CurrentUser,
    status: OrderStatus | None = None,
    user_id: int | None = Query(default=None, description="Admins only; ignored for customers"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    items, total = order_service.list_orders(
        db, user, status=status, user_id=user_id, limit=limit, offset=offset
    )
    return Page[OrderRead](
        items=[OrderRead.model_validate(i) for i in items], total=total, limit=limit, offset=offset
    )


@router.get("/{order_id}", response_model=OrderRead, summary="Get one order")
def get_order(order_id: int, db: DbSession, user: CurrentUser):
    return order_service.get_order_for_user(db, order_id, user)


@router.post("/{order_id}/cancel", response_model=OrderRead, summary="Cancel my order")
def cancel_order(order_id: int, db: DbSession, user: CurrentUser):
    order = order_service.get_order_for_user(db, order_id, user)
    return order_service.transition(db, order, OrderStatus.CANCELLED)


@router.patch("/{order_id}/status", response_model=OrderRead, summary="Change order status (admin)")
def update_order_status(order_id: int, body: OrderStatusUpdate, db: DbSession, _admin: AdminUser):
    order = order_service.get_order_for_user(db, order_id, _admin)
    return order_service.transition(db, order, body.status)
