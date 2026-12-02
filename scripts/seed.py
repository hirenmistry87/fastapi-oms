"""Create an admin user and a few sample products.

    SEED_ADMIN_EMAIL=admin@example.com SEED_ADMIN_PASSWORD='Str0ng-passw0rd!' python -m scripts.seed

There is deliberately no default admin password.
"""
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Product, Role
from app.schemas.user import UserCreate
from app.services import user_service

SAMPLE_PRODUCTS = [
    ("KB-001", "Mechanical Keyboard", "Hot-swappable, 75% layout", 8999, 50),
    ("MS-002", "Wireless Mouse", "Ergonomic, 2.4GHz + Bluetooth", 3499, 120),
    ("MN-003", "27-inch Monitor", "QHD IPS, 144Hz", 25900, 15),
    ("HD-004", "USB-C Hub", "7-in-1 with HDMI and SD reader", 4599, 80),
]


def main() -> None:
    s = get_settings()
    if not s.seed_admin_email or not s.seed_admin_password:
        raise SystemExit("Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD first.")

    with SessionLocal() as db:
        if user_service.get_by_email(db, s.seed_admin_email) is None:
            user_service.create_user(
                db,
                UserCreate(email=s.seed_admin_email, full_name="Admin", password=s.seed_admin_password),
                role=Role.ADMIN,
            )
            print(f"Created admin {s.seed_admin_email}")
        else:
            print("Admin already exists")

        for sku, name, desc, price, stock in SAMPLE_PRODUCTS:
            if db.scalar(select(Product).where(Product.sku == sku)) is None:
                db.add(Product(sku=sku, name=name, description=desc, price_cents=price, stock=stock))
        db.commit()
        print("Sample products ready")


if __name__ == "__main__":
    main()
