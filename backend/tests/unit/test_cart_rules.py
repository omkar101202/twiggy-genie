"""Cart request checks that need no database."""
import pytest

from app.core.errors import AppError
from app.services.cart import MAX_QUANTITY, CartChange, check_change


def code_of(change: CartChange) -> str:
    with pytest.raises(AppError) as e:
        check_change(change)
    return e.value.code


def test_only_dish_id_is_required_and_defaults_are_add_one_no_replace():
    c = CartChange(dish_id="D0001")
    assert (c.quantity, c.mode, c.replace_cart, c.exclude_allergens) == (1, "add", False, [])
    assert check_change(c) == []


def test_negative_and_non_whole_quantities_are_refused():
    assert code_of(CartChange("D0001", quantity=-1)) == "INVALID_QUANTITY"
    assert code_of(CartChange("D0001", quantity=1.5)) == "INVALID_QUANTITY"
    assert code_of(CartChange("D0001", quantity=True)) == "INVALID_QUANTITY"


def test_zero_and_the_maximum_pass_the_request_check():
    check_change(CartChange("D0001", quantity=0))
    check_change(CartChange("D0001", quantity=MAX_QUANTITY, mode="set"))
    assert MAX_QUANTITY == 20


def test_mode_must_be_add_or_set():
    assert code_of(CartChange("D0001", mode="replace")) == "INVALID_MODE"


def test_dish_id_must_be_given():
    assert code_of(CartChange("")) == "INVALID_DISH_ID"
    assert code_of(CartChange("   ")) == "INVALID_DISH_ID"
    assert code_of(CartChange("D" * 21)) == "INVALID_DISH_ID"


def test_extra_allergens_are_normalised_and_limited():
    assert check_change(CartChange("D0001", exclude_allergens=["Peanuts", "milk"])) == ["dairy", "peanut"]
    assert code_of(CartChange("D0001", exclude_allergens=["x"] * 21)) == "INVALID_ALLERGENS"
    assert code_of(CartChange("D0001", exclude_allergens=[" "])) == "INVALID_ALLERGENS"
    assert code_of(CartChange("D0001", exclude_allergens=["a" * 41])) == "INVALID_ALLERGENS"
