from sqlalch.model import Product, session

# products = [
#     Product(name="Laptop", price=999.99),
#     Product(name="Smartphone", price=599.50),
#     Product(name="Tablet", price=349.99),
#     Product(name="Headphones", price=149.99),
#     Product(name="Mouse", price=29.99)
# ]
# session.add_all(products)
# session.commit()
# session.close()

# query = session.query(Product).all()
# for product in query:
#     print(product.name, product.price)

# query = session.query(Product).filter(Product.price < 50).update({"price": Product.price * 1.10})
# session.commit()

# query = session.query(Product).filter(Product.name == "Mouse").delete()
# session.commit()