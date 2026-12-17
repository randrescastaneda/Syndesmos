"""Calculate the item value before adding freight."""


def subtotal(price, quantity):
    return price * quantity


def invoice(price, quantity, freight):
    return subtotal(price, quantity) + freight


def sample(price):
    return subtotal(price, 1)
