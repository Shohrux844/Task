from sqlalchemy import String, Integer, DECIMAL
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, Mapped, relationship, mapped_column, sessionmaker

engine = create_engine("postgresql+psycopg2://postgres:1@localhost:5432/postgres")
Base = declarative_base()


class Product(Base):
    __tablename__ = 'products'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50))
    price: Mapped[float] = mapped_column(DECIMAL(10, 2))


Base.metadata.create_all(engine)

session = sessionmaker(bind=engine)()



