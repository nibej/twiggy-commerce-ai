
from app.core.database import engine
from app.models import Base, CustomerPreference

print("Creating customer_preferences table...")

CustomerPreference.__table__.create(
    bind=engine,
    checkfirst=True,
)

print("Customer preferences table created successfully.")
