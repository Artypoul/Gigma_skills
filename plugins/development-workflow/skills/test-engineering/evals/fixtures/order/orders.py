"""Disposable E02 baseline. The caller supplies an isolated SQLite connection."""


def initialize(connection):
    connection.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, request_key TEXT NOT NULL)")


def create_order(connection, key, *, lose_response=False):
    with connection:
        order = connection.execute("INSERT INTO orders(request_key) VALUES (?)", (key,))
    if lose_response:
        raise TimeoutError("response lost after commit")
    return order.lastrowid
