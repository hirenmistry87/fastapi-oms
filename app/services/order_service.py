"""Order business rules. Routes stay thin; everything transactional lives here."""
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models import Order, OrderItem, OrderStatus, Product, Role, User
from app.schemas.order import OrderCreate

# Order lifecycle (a tiny state machine). Anything not listed is rejected.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


def create_order(db: Session, user: User, payload: OrderCreate) -> Order:
    # Merge duplicate lines so the same product twice is one stock operation.
    wanted: dict[int, int] = {}
    for line in payload.items:
        wanted[line.product_id] = wanted.get(line.product_id, 0) + line.quantity

    order = Order(
        user_id=user.id,
        status=OrderStatus.PENDING,
        total_cents=0,
        shipping_address=payload.shipping_address,
    )
    total = 0
    try:
        for product_id in sorted(wanted):  # stable lock order
            qty = wanted[product_id]
            product = db.get(Product, product_id)
            if product is None or not product.is_active:
                raise NotFoundError(f"Product {product_id} not found")

            # Atomic compare-and-decrement: no read-modify-write race, no overselling.
            result = db.execute(
                update(Product)
                .where(Product.id == product_id, Product.stock >= qty)
                .values(stock=Product.stock - qty)
            )
            if result.rowcount != 1:  # type: ignore[attr-defined]
                raise ConflictError(
                    f"Insufficient stock for product {product_id}", code="insufficient_stock"
                )

            order.items.append(
                OrderItem(
                    product_id=product_id,
                    product_name=product.name,
                    quantity=qty,
                    unit_price_cents=product.price_cents,
                )
            )
            total += qty * product.price_cents

        order.total_cents = total
        db.add(order)
        db.commit()  # stock changes + order + items commit together or not at all
    except Exception:
        db.rollback()
        raise
    db.refresh(order)
    return order


def get_order_for_user(db: Session, order_id: int, user: User) -> Order:
    order = db.get(Order, order_id)
    # 404 (not 403) for other people's orders so ids can't be probed.
    if order is None or (user.role != Role.ADMIN and order.user_id != user.id):
        raise NotFoundError("Order not found")
    return order


def list_orders(
    db: Session,
    user: User,
    *,
    status: OrderStatus | None,
    user_id: int | None,
    limit: int,
    offset: int,
) -> tuple[list[Order], int]:
    stmt = select(Order)
    if user.role == Role.ADMIN:
        if user_id is not None:
            stmt = stmt.where(Order.user_id == user_id)
    else:
        stmt = stmt.where(Order.user_id == user.id)
    if status is not None:
        stmt = stmt.where(Order.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(Order.id.desc()).limit(limit).offset(offset)).all()
    return list(items), total


def transition(db: Session, order: Order, new_status: OrderStatus) -> Order:
    if new_status not in ALLOWED_TRANSITIONS[order.status]:
        raise ConflictError(
            f"Cannot move order from '{order.status.value}' to '{new_status.value}'",
            code="invalid_transition",
        )
    try:
        if new_status == OrderStatus.CANCELLED:
            for item in order.items:  # give the stock back
                db.execute(
                    update(Product)
                    .where(Product.id == item.product_id)
                    .values(stock=Product.stock + item.quantity)
                )
        order.status = new_status
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(order)
    return order
