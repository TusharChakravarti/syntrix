import os
import json
import re
from pathlib import Path
from typing import Optional

MAX_RETRIES = 3


def simple_function(name: str) -> str:
    return f"Hello {name}"


def recursive_function(n: int) -> int:
    if n <= 1:
        return 1
    return n * recursive_function(n - 1)


async def async_function(user_id: int):
    return await fetch_user(user_id)


def outer_function(value):
    def inner_function():
        return value

    return inner_function()


def conditional_function(value):
    if value > 0:
        def positive_helper():
            return "positive"

        return positive_helper()
    else:
        return "non-positive"


class BaseService:
    def __init__(self, name: str):
        self.name = name

    def get_name(self):
        return self.name


class PaymentService(BaseService):
    @staticmethod
    def validate_amount(amount: float) -> bool:
        return amount > 0

    @classmethod
    def create(cls, name: str):
        return cls(name)

    async def process_payment(self, amount: float):
        def validate():
            return self.validate_amount(amount)

        if validate():
            return self.charge(amount)

        return None

    def charge(self, amount: float):
        return {"amount": amount, "status": "success"}


class OuterClass:
    class InnerClass:
        def inner_method(self):
            return "nested"


class EmptyClass:
    pass


def function_with_parameters(
    user_id,
    /,
    name="Guest",
    *args,
    active=True,
    **kwargs
):
    return user_id, name, args, active, kwargs


def function_with_exceptions(value):
    try:
        return int(value)
    except ValueError as error:
        print(error)
    finally:
        print("Finished")


def generator_function(items):
    for item in items:
        yield item


def comprehension_function(items):
    return [item * 2 for item in items if item > 0]


def function_with_match(value):
    match value:
        case 1:
            return "one"
        case 2:
            return "two"
        case _:
            return "other"


def function_with_global():
    global MAX_RETRIES
    MAX_RETRIES += 1


def function_with_nonlocal():
    count = 0

    def increment():
        nonlocal count
        count += 1

    increment()
    return count


def multiple_calls():
    user = fetch_user(1)
    save_user(user)
    send_email(user)
    return user


def fetch_user(user_id):
    return {"id": user_id}


def save_user(user):
    return True


def send_email(user):
    return True


def module_calls(path):
    return os.path.join(path, "data.json")


@staticmethod
def decorated_function():
    return True

# Import edge cases
import os, sys
import numpy as np
import pandas as pd
from os.path import join, exists
from .utils import helper
from collections import *

def outer_decorator(func):
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper


@outer_decorator
@staticmethod
def decorated_function():
    pass


class Animal:
    pass


class Dog(Animal):
    pass


class GoldenRetriever(Dog):
    pass