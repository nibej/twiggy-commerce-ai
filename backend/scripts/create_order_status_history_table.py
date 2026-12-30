from app.core.database import engine
from app.models import Base, OrderStatusHistory

def main():
    OrderStatusHistory.__table__.create(
        bind=engine,
        checkfirst=True,
    )
    print("Order status history table created successfully.")

if __name__ == "__main__":
    main()