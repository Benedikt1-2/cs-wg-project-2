"""Tests for logic.py. Run with:  python -m pytest"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import logic  # noqa: E402


def test_balances_split_equally():
    # Oskar (1) pays 90 for three people -> he gets 60 back, the other two owe 30 each
    bal = logic.balances([1, 2, 3], [(1, 90.0, [1, 2, 3])])
    assert bal == {1: 60.0, 2: -30.0, 3: -30.0}


def test_settle_brings_everyone_to_zero():
    bal = logic.balances([1, 2, 3], [(1, 90.0, [1, 2, 3]), (2, 30.0, [2, 3])])
    transfers = logic.settle(bal)
    for frm, to, value in transfers:  # book every transfer like the "Paid" button does
        bal[frm] += value
        bal[to] -= value
    assert all(abs(v) < 0.01 for v in bal.values())


def test_rota_wraps_around():
    assert logic.next_assignee([1, 2, 3], 2) == 3
    assert logic.next_assignee([1, 2, 3], 3) == 1


def test_blockers():
    curry = {"name": "Chickpea Curry", "ingredients": "2 cans chickpeas; 1 eggplant", "diet": "vegan", "allergens": ""}
    steak = {"name": "Steak", "ingredients": "beef", "diet": "meat", "allergens": ""}
    vegan = {"name": "Mira", "diet": "vegan", "allergies": "", "dislikes": ""}
    picky = {"name": "Oskar", "diet": "any", "allergies": "", "dislikes": "chickpea, egg"}
    assert logic.blockers(curry, [vegan]) == []
    assert logic.blockers(steak, [vegan]) == ["Mira is vegan"]
    # 'chickpea' also blocks 'chickpeas', but 'egg' must not block 'eggplant'
    assert logic.blockers(curry, [picky]) == ["Oskar doesn't like chickpea"]


def test_shopping_merges_same_product():
    # olive oil from two recipes -> one line with the sum; cups are converted (1/4 cup = 4 tablespoons)
    updates, inserts = logic.merge_shopping([(7, "1 tablespoon olive oil · Pesto Pasta")],
                                            ["2 tablespoons olive oil", "¼ cup olive oil, or as needed"], "Risotto")
    assert updates == {7: "7 tablespoons olive oil · Pesto Pasta + Risotto"}
    assert inserts == []


def test_shopping_keeps_different_products_apart():
    # within one recipe: the two egg lines are added up, salt gets its amount, garlic in cloves stays alone
    updates, inserts = logic.merge_shopping([], ["salt to taste", "1 teaspoon salt", "2 large eggs", "1 large egg",
                                                 "3 cloves garlic, minced"], "Carbonara")
    assert updates == {}
    assert inserts == ["1 teaspoon salt · Carbonara", "3 large eggs · Carbonara", "3 cloves garlic · Carbonara"]


def test_shopping_merges_similar_names():
    # size words, the order of unit and name and words like 'extra-virgin' don't make a different product
    updates, inserts = logic.merge_shopping([], ["2 large cloves garlic, minced", "3 cloves garlic", "1 garlic clove",
                                                 "¼ cup extra-virgin olive oil", "2 tablespoons olive oil",
                                                 "1 onion, chopped", "1 large onion", "1 red onion"], "Pasta")
    assert inserts == ["6 cloves garlic · Pasta", "⅜ cup olive oil · Pasta", "2 onions · Pasta", "1 red onion · Pasta"]
