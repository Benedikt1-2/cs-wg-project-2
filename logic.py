"""The rules of the app as plain functions: no Streamlit, no database, so they are easy to test."""

import re


def ids(text) -> list[int]:
    """'1,3' -> [1, 3]"""
    return [int(x) for x in str(text).split(",") if x.strip()]


def words(text) -> list[str]:
    """'Tofu, mushrooms' -> ['tofu', 'mushrooms']"""
    return [w.strip().lower() for w in str(text).split(",") if w.strip()]


# ---------- Fair Split ----------
def balances(member_ids, expenses) -> dict:
    """expenses = list of (payer, amount_chf, shared_by ids).
    Result per person: positive = gets money back, negative = owes money."""
    bal = {m: 0.0 for m in member_ids}
    for payer, amount, shared_by in expenses:
        if not shared_by:
            continue
        bal[payer] = bal.get(payer, 0) + amount           # the payer laid out the whole amount
        for m in shared_by:
            bal[m] = bal.get(m, 0) - amount / len(shared_by)  # everyone sharing owes an equal part
    return bal


def settle(bal: dict) -> list[tuple]:
    """Few transfers that bring every balance to zero: the biggest debtor pays the biggest creditor, repeat.
    Returns (from, to, amount) tuples."""
    creditors = sorted([[m, v] for m, v in bal.items() if v > 0.005], key=lambda x: -x[1])
    debtors = sorted([[m, -v] for m, v in bal.items() if v < -0.005], key=lambda x: -x[1])
    transfers, i, j = [], 0, 0
    while i < len(debtors) and j < len(creditors):
        pay = min(debtors[i][1], creditors[j][1])  # as much as both sides allow
        transfers.append((debtors[i][0], creditors[j][0], round(pay, 2)))
        debtors[i][1] -= pay
        creditors[j][1] -= pay
        if debtors[i][1] < 0.005:   # this debtor is done, move on to the next
            i += 1
        if creditors[j][1] < 0.005:
            j += 1
    return [t for t in transfers if t[2] >= 0.01]


# ---------- Cleaning rota ----------
def next_assignee(member_ids: list, current):
    """The next person in flat order; after the last one it starts again at the first."""
    if current not in member_ids:
        return member_ids[0]
    return member_ids[(member_ids.index(current) + 1) % len(member_ids)]


# ---------- Cooking ----------
# How strict a person is / which people a recipe can serve. A recipe fits if its level >= the person's level.
DIET_LEVEL = {"any": 0, "meat": 0, "pesce": 1, "veg": 2, "vegan": 3}


def blockers(recipe: dict, people: list[dict]) -> list[str]:
    """Why a recipe doesn't work for the people at the table. Empty list = it suits everyone."""
    out = []
    text = (recipe["name"] + " " + recipe["ingredients"]).lower()
    for p in people:
        if DIET_LEVEL[p["diet"]] > DIET_LEVEL[recipe["diet"]]:
            out.append(f"{p['name']} is {p['diet']}")
        for a in set(words(p["allergies"])) & set(words(recipe["allergens"])):
            out.append(f"{p['name']} can't eat {a}")
        for w in words(p["dislikes"]):
            # whole words only (plural allowed): 'egg' blocks 'eggs' but not 'eggplant', 'pea' not 'peanut'
            if re.search(rf"\b{re.escape(w)}(s|es)?\b", text):
                out.append(f"{p['name']} doesn't like {w}")
    return out


# ---------- Shopping list ----------
# A list entry is stored as text: "3 tablespoons olive oil · Pesto Pasta + Risotto"
#                                  amount  unit      name       which recipes need it
# Entries for the same product are merged, so two recipes with olive oil give ONE line with the sum.

FRACTIONS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}
# unit -> (group, size in the group's smallest unit). Same group = can be added up, e.g. cups and tablespoons.
UNITS = {"teaspoon": ("volume", 1), "tablespoon": ("volume", 3), "fluid ounce": ("volume", 6), "cup": ("volume", 48),
         "pint": ("volume", 96), "quart": ("volume", 192), "ml": ("ml", 1), "l": ("ml", 1000),
         "ounce": ("weight", 1), "pound": ("weight", 16), "g": ("g", 1), "kg": ("g", 1000),
         "clove": ("clove", 1), "pinch": ("pinch", 1), "dash": ("dash", 1), "slice": ("slice", 1),
         "can": ("can", 1), "package": ("package", 1), "jar": ("jar", 1), "bunch": ("bunch", 1),
         "stalk": ("stalk", 1), "sprig": ("sprig", 1), "head": ("head", 1), "bulb": ("bulb", 1), "stick": ("stick", 1)}
UNIT_WORDS = {"tsp": "teaspoon", "tbsp": "tablespoon", "lb": "pound", "lbs": "pound", "oz": "ounce",
              "pinches": "pinch", "dashes": "dash", "bunches": "bunch"}
SEP = " · "  # between the product and the recipes that need it


def _amount(text: str):
    """Reads an amount at the start: '1 ½ cups' -> (1.5, 'cups'), '1/2 cup' -> (0.5, 'cup'), 'salt' -> (None, 'salt')."""
    # '1 1/2' or '1/2' first, then '1 ½', '½' or '2'
    m = re.match(r"(?:(\d+)\s+)?(\d+/\d+)\s*", text) or re.match(r"(\d+(?:\.\d+)?)?\s*([¼½¾⅓⅔⅛⅜⅝⅞])?\s*", text)
    whole, frac = m.group(1), m.group(2)
    if whole is None and frac is None:
        return None, text
    value = float(whole or 0)
    if frac:
        value += FRACTIONS[frac] if frac in FRACTIONS else int(frac.split("/")[0]) / int(frac.split("/")[1])
    return value, text[m.end():]


def _unit(text: str):
    """Reads a unit after the amount: 'tablespoons olive oil' -> ('tablespoon', 'olive oil')."""
    pack = re.match(r"(\(\d+(?:\.\d+)? (?:fluid ounce|ounce|pound|g|ml)\) \w+?)(?:e?s)?\b\s*", text)
    if pack:  # '(8 ounce) package cream cheese': the package size belongs to the unit
        return pack.group(1), text[pack.end():]
    # an optional size first: '2 large cloves garlic' -> unit 'clove'
    m = re.match(r"(?:(?:extra[- ])?large|medium|small|heaping|level|scant|generous)?\s*(fluid ounces?|[a-z]+)\.?\s+",
                 text, re.IGNORECASE)
    if m:
        word = m.group(1).lower()
        word = UNIT_WORDS.get(word, word)
        if word not in UNITS and word.endswith("s") and word[:-1] in UNITS:  # plural: 'cups' -> 'cup'
            word = word[:-1]
        if word in UNITS:
            return word, text[m.end():]
    return "", text


def _clean_name(name: str) -> str:
    """'olive oil, or as needed' -> 'olive oil', 'onion, finely chopped' -> 'onion', 'pepper (Optional)' -> 'pepper'."""
    name = re.sub(r"\([^)]*\)", "", name)  # anything in brackets
    name = name.split(" - ")[0]
    # cut at a comma only if a preparation note follows ('skinless, boneless chicken' stays whole)
    name = re.split(r",\s*(?=(?:\w+ly )?(?:chopped|diced|minced|sliced|peeled|cut|divided|softened|melted|beaten|"
                    r"drained|rinsed|thawed|cubed|grated|shredded|crushed|halved|quartered|trimmed|seeded|pitted|"
                    r"cooked|or|at|for|plus|room|to|as|such|optional)\b)", name, flags=re.IGNORECASE)[0]
    name = re.sub(r"\b(?:or )?(?:to taste|as needed)\b.*", "", name)
    return re.sub(r"\s+", " ", name).strip(" ,")


def parse_item(text: str) -> dict:
    """'2 tablespoons olive oil · Pesto Pasta' -> {'amount': 2.0, 'unit': 'tablespoon', 'name': 'olive oil',
    'recipes': ['Pesto Pasta']}"""
    product, _, recipes = text.partition(SEP)
    amount, rest = _amount(product.strip())
    unit, rest = _unit(rest) if amount is not None else ("", rest)
    name = re.sub(r"^of\s+", "", _clean_name(rest) or rest.strip())  # 'pinch of salt' -> 'salt'
    *first, last = name.split() or [""]
    single = last.lower()[:-2] if last.lower().endswith("es") and last.lower()[:-2] in UNITS else last.lower().rstrip("s")
    if amount is not None and not unit and first and single in UNITS:  # '1 garlic clove' -> unit 'clove', 'garlic'
        unit, name = single, " ".join(first)
    return {"amount": amount, "unit": unit, "name": name, "recipes": [r for r in recipes.split(" + ") if r]}


def _number(x: float) -> str:
    """2.0 -> '2', 1.5 -> '1 ½', 0.333 -> '⅓', 2.4 -> '2.4'"""
    whole, rest = int(x), x - int(x)
    for sign, value in FRACTIONS.items():
        if abs(rest - value) < 0.02:
            return f"{whole} {sign}" if whole else sign
    if rest > 0.98:
        return str(whole + 1)
    return f"{round(x, 2):g}"


def _is_nice(x: float) -> bool:
    """True for amounts that read well: 3, 1 ½, ¾ (not 0.28)."""
    rest = x - int(x)  # the part after the decimal point
    return rest < 0.02 or rest > 0.98 or any(abs(rest - v) < 0.02 for v in FRACTIONS.values())


def _readable(amount: float, unit: str) -> tuple[float, str]:
    """0.28125 cup -> (4.5, 'tablespoon'): if an added-up amount reads badly, use a smaller unit of the same kind."""
    if _is_nice(amount) or unit not in UNITS:
        return amount, unit
    group, size = UNITS[unit]
    kitchen = ("cup", "tablespoon", "teaspoon", "pound", "ounce", "l", "ml", "kg", "g")  # units people cook with
    smaller = sorted([(s, u) for u, (g, s) in UNITS.items() if g == group and s < size and u in kitchen], reverse=True)
    for s, u in smaller:
        if _is_nice(amount * size / s):
            return amount * size / s, u
    return amount, unit


def format_item(item: dict) -> str:
    """The opposite of parse_item: the dict back to one line of text."""
    words = []
    if item["amount"] is not None:
        item = {**item}  # a copy, so the caller's dict stays as it is
        item["amount"], item["unit"] = _readable(item["amount"], item["unit"])
        words.append(_number(item["amount"]))
        unit = item["unit"]
        if unit and item["amount"] > 1 and unit not in ("ml", "l", "g", "kg"):  # plural
            unit = unit + ("es" if unit.endswith(("ch", "sh")) else "s")
        if unit:
            words.append(unit)
    name = item["name"]
    if item["amount"] is not None and item["amount"] > 1 and not item["unit"] and not name.endswith("s"):
        name += "es" if name.endswith(("ch", "sh", "tomato", "potato")) else "s"  # '2 onion' -> '2 onions'
    words.append(name)
    text = " ".join(words)
    return text + (SEP + " + ".join(item["recipes"]) if item["recipes"] else "")


# Words that describe size, freshness or preparation but not WHICH product it is. They are ignored when comparing,
# so 'large eggs' = 'eggs' and 'extra-virgin olive oil' = 'olive oil'. Words like 'red', 'dried' or 'unsalted'
# are NOT in the list: a red onion is a different product than an onion.
DESCRIPTIONS = {"large", "medium", "small", "jumbo", "extra", "fresh", "freshly", "chopped", "finely", "coarsely",
                "roughly", "thinly", "minced", "diced", "sliced", "grated", "shredded", "crushed", "cubed", "halved",
                "peeled", "packed", "softened", "melted", "virgin", "ground", "whole", "raw", "ripe", "about"}


def product_key(name: str) -> str:
    """'2 Large Eggs' style names -> a comparable key: 'Extra-virgin olive oil' -> 'olive oil', 'large eggs' -> 'egg'."""
    words = re.sub(r"[^a-z ]", " ", name.lower()).split()  # 'extra-virgin' -> 'extra virgin'
    words = [w for w in words if w not in DESCRIPTIONS]
    words = [re.sub(r"(?<=\w{3})(?:es|s)$", "", w) for w in words]  # plural -> singular: 'tomatoes' -> 'tomato'
    return " ".join(words)


def _same_product(a: str, b: str) -> bool:
    """'large cloves garlic' and 'garlic', 'extra-virgin olive oil' and 'olive oil' are the same product."""
    return product_key(a) != "" and product_key(a) == product_key(b)


def _add(old: dict, new: dict) -> bool:
    """Adds new into old if they are the same product in compatible units. Returns False if they don't fit."""
    if not _same_product(old["name"], new["name"]):
        return False
    if old["amount"] is not None and new["amount"] is not None:
        if old["unit"] == new["unit"]:
            old["amount"] += new["amount"]
        elif old["unit"] in UNITS and new["unit"] in UNITS and UNITS[old["unit"]][0] == UNITS[new["unit"]][0]:
            old["amount"] += new["amount"] * UNITS[new["unit"]][1] / UNITS[old["unit"]][1]  # e.g. cup -> tablespoons
        else:
            return False  # e.g. '2 cloves garlic' and '1 teaspoon garlic': keep two lines
    elif new["amount"] is not None:  # 'salt' + '1 teaspoon salt' -> '1 teaspoon salt'
        old["amount"], old["unit"] = new["amount"], new["unit"]
    # show the plainer name ('olive oil' instead of 'extra-virgin olive oil'), but keep a plural: '1 egg' + '2 eggs'
    many = old["amount"] is not None and old["amount"] > 1 and not old["unit"]
    old["name"] = min([old["name"], new["name"]], key=lambda n: (many and not n.endswith("s"), len(n)))
    old["recipes"] += [r for r in new["recipes"] if r not in old["recipes"]]
    return True


def merge_shopping(open_items: list[tuple], new_lines: list[str], recipe: str = "") -> tuple[dict, list[str]]:
    """Adds new_lines to the open (not ticked) items of the shopping list and merges the same products.
    open_items: [(id, text), ...] from the database. Returns ({id: new text} for entries that changed,
    [texts of new entries])."""
    entries = [[i, parse_item(t)] for i, t in open_items]
    changed = set()  # python ids of the entries that got something added
    for line in new_lines:
        new = parse_item(line)
        new["recipes"] = [recipe] if recipe else []
        for entry in entries:
            if _add(entry[1], new):
                changed.add(id(entry))
                break
        else:  # no break: nothing to merge with -> a new entry
            entries.append([None, new])
    updates = {e[0]: format_item(e[1]) for e in entries if e[0] is not None and id(e) in changed}
    inserts = [format_item(e[1]) for e in entries if e[0] is None]
    return updates, inserts
