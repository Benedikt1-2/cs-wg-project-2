"""Builds data/recipes.csv.gz, the recipe file the app reads, from the Kaggle dataset
"Recipes Dataset: 64k Dishes" (https://www.kaggle.com/datasets/prashantsingh001/recipes-dataset-64k-dishes, CC0).
The app itself never runs this file.

Run once:  python tools/make_recipe_csv.py path/to/1_Recipe_csv.csv

The Kaggle file has, per row: recipe_title, category, subcategory, description, ingredients, directions.
It has NO course, cuisine, diet or allergens, so this script works them out:
  course + cuisine + tags  <- from the recipe's categories (e.g. "Mexican Main Dishes" -> main, mexican)
  diet + allergens         <- from words in the ingredient list (e.g. "chicken" -> meat, "flour" -> Gluten)
These are estimates, so the app tells users to check the ingredients if someone has an allergy.
"""

import json
import os
import re
import sys

import pandas as pd

MIN_TAG_COUNT = 100  # a category becomes a tag only if at least 100 recipes have it (fewer, more meaningful tags)


# ---------- 1. course: which part of the meal ----------
# Each category name is checked against these patterns from top to bottom; the first match decides.
# The order matters: "Chicken Salads" must become salad (checked before main), "Beef Pie" main (before dessert).
COURSE_RULES = [
    ("drinks", r"cocktail|drink|margarita|martini|smoothie|lemonade|eggnog|mojito|sangria|punch|bloody mar|shots|liqueur"),
    ("other", r"canning|preserving|pickle|jams|jellies|relish|chutney|brine|spice blend|seasoning|marinade|dressing|"
              r"gravy|gravies|sauce|syrup|frosting|icing|butters"),
    ("soup", r"soup|stew|chili|chowder|gumbo|borscht|gazpacho"),
    ("salad", r"salad|coleslaw"),
    ("breakfast", r"breakfast|brunch|pancake|waffle|french toast|omelet|frittata|oatmeal|overnight oats|granola|quiche|strata"),
    ("snack", r"appetizer|snack|dip|spread|salsa|guacamole|hummus|bruschetta|canape|party mix|popcorn|nacho|"
              r"poppers|deviled egg|wings|antipast|tapas|cheese ball|jerky|energy balls|egg roll"),
    ("side", r"side dish|mashed potato|fries|baked beans|scalloped potato|yams"),
    ("main", r"main dish|dinner|casserole|beef|pork|chicken|lamb|turkey|veal|ham|steak|roast|ribs|seafood|burger|"
             r"pizza|lasagna|meatloaf|meatball|pasta|spaghetti|fettucc?in|linguine|ziti|gnocchi|carbonara|taco|"
             r"enchilada|burrito|fajita|calzone|sandwich|wrap|curry|stir-fr|fried rice|dumpling|noodle|"
             r"stroganoff|goulash|shepherd|sloppy joe|cabbage roll|stuffed|bowl|savory|sausage|salmon|fish|shrimp"),
    ("dessert", r"dessert|cake|cookie|pie|brownie|blondie|fudge|candy|ice cream|cheesecake|cupcake|cobbler|crisp|"
                r"crumble|mousse|pudding|custard|tart|biscotti|macaroon|doughnut|treats|bars|truffle"),
    ("baking", r"bread|muffin|roll|bun|biscuit|bagel|pizza dough|crust|pastr|scone|pretzel|cracker|flatbread|challah"),
]


def first_course(text: str, rules=COURSE_RULES):
    """The course of the first rule whose pattern appears in the text, or None."""
    for course, pattern in rules:
        if re.search(pattern, text.lower()):
            return course
    return None


def course_of(categories: list, title: str) -> str:
    """Every category votes for one course; the course with the most votes wins.
    Ties go to the course listed first in COURSE_RULES, except 'other', which only wins if nothing else is left.
    If the categories only point to 'other' (or to nothing, e.g. just "Christmas"), the title decides:
    "Apple Cider Beef Stew" in the category "Dutch Oven Recipes" becomes a soup."""
    votes = [c for c in map(first_course, categories) if c]
    order = [c for c, _ in COURSE_RULES if c != "other"] + ["other"]
    best = max(set(votes), key=lambda c: (votes.count(c), -order.index(c))) if votes else "other"
    if best == "other":
        best = first_course(title, [r for r in COURSE_RULES if r[0] != "other"]) or "other"
    return best


# ---------- 2. cuisine: where a dish comes from ----------
# Only categories that clearly name a country or a typical dish. "French Fries", "French Toast",
# "German Chocolate Cake" and "Turkey" (the bird) are deliberately NOT matched.
CUISINE_RULES = {
    "italian": r"^italian|authentic italian|lasagna|gnocchi|ziti|^spaghetti$|fettucc?ini|linguine|antipast|bruschetta|"
               r"calzone|carbonara|chicken parmesan|cacciatore|marsala|minestrone|biscotti|polenta|pesto|risotto|pizza",
    "mexican": r"mexican|taco|enchilada|burrito|fajita|nacho|guacamole|salsa|quesadilla|tamale",
    "asian": r"chinese|korean|japanese|thai|filipino|vietnam|asian|fried rice|egg roll|stir-fr|bulgogi|teriyaki|"
             r"adobo|lunar new year",
    "indian": r"indian|diwali|curry",
    "middle eastern": r"middle eastern|hummus|falafel",
    "mediterranean": r"greek|mediterranean|tapas",
    "french": r"french main|french onion|crepe",
    "american": r"southern|cajun|creole|louisiana|hawaiian|burger|sloppy joe|buffalo|cornbread|gumbo|thanksgiving|"
                r"4th of july|memorial day|labor day|mardi gras|macaroni and cheese",
}


def cuisine_of(categories: list) -> str:
    votes = [c for cat in categories for c, p in CUISINE_RULES.items() if re.search(p, cat.lower())]
    return max(set(votes), key=votes.count) if votes else "other"  # most dishes have no clear cuisine


# ---------- 3. diet and allergens: from the ingredient words ----------
# \b = word boundary, so "ham" does not match "graham", "nuts" does not match "nutmeg".
MEAT = r"\b(chicken|beef|pork|bacon|hams?|sausages?|turkey|lamb|veal|steaks?|prosciutto|salami|pepperoni|chorizo|duck|" \
       r"venison|meatballs?|brisket|pancetta|gelatin|jell-?o|lard|hot dogs?|bratwurst|kielbasa|pastrami|ribs|smokies|" \
       r"frankfurters?|spam|jerky|bologna)\b"
FISH = r"\b(fish|salmon|tuna|cod|tilapia|anchov\w*|sardines?|trout|halibut|catfish|haddock|snapper|swordfish|mahi|" \
       r"worcestershire)\b"  # Worcestershire sauce contains anchovies
SHELLFISH = r"\b(shrimps?|prawns?|crabs?|crabmeat|lobsters?|scallops?|clams?|mussels?|oysters?|calamari|squid|crawfish)\b"
DAIRY = r"\b(milk|butter|buttermilk|cheeses?|cream|yogh?urt|ghee|whey|half-and-half|parmesan|mozzarella|cheddar|" \
        r"ricotta|feta|mascarpone|alfredo|kefir|paneer|pesto|caprese|queso|brie|gouda|gruyere|provolone|custard)\b"
EGG = r"\b(eggs?|yolks?|mayonnaise|mayo|meringue)\b"
OTHER_ANIMAL = r"\b(honey|marshmallows?)\b"  # vegetarian, but not vegan
GLUTEN = r"\b(flour|wheat|breads?|breadcrumbs|crumbs|panko|pasta|spaghetti|noodles|macaroni|lasagna|fettucc?ine|" \
         r"linguine|penne|rotini|ziti|orzo|couscous|barley|rye|bulgur|semolina|tortillas?|crackers?|cookies|" \
         r"cake mix|biscuits?|crust|pastry|phyllo|croutons|beer|soy sauce|teriyaki|buns?|rolls?|pretzels?|graham|" \
         r"wonton|pizza dough|bagels?|muffins?|seitan|farro|spelt|malt)\b"
NUTS = r"\b(almonds?|walnuts?|pecans?|cashews?|pistachios?|hazelnuts?|macadamias?|peanuts?|pine nuts|nuts|" \
       r"nutella|praline|marzipan|chestnuts?)\b"
SOY = r"\b(soy|soya|tofu|edamame|miso|tempeh|soybeans?|teriyaki|tamari)\b"
SESAME = r"\b(sesame|tahini|hummus)\b"

# Phrases removed before the checks above, because they only LOOK like an allergen:
# "peanut butter" is nuts but not dairy, "eggplant" is no egg, "rice flour" has no gluten, ...
NOT_DAIRY = r"(peanut|almond|cashew|nut|seed|apple|cocoa|coconut|vegan|plant-based|dairy-free|non-dairy) (butter|milk|" \
            r"cream|cheese|yogh?urt)|(soy|oat|rice|almond|coconut) milk|cream of tartar|cream of coconut|butternut"
NOT_EGG = r"eggplants?|vegan mayo\w*|egg substitute"
NOT_GLUTEN = r"(almond|rice|coconut|corn|chickpea|tapioca|potato|oat|cassava|buckwheat|gluten-free|gluten free) " \
             r"(flour|noodles|pasta|bread|tortillas?|crackers?)|corn tortillas?|buckwheat|gluten-free \w+"
NOT_NUTS = r"water chestnuts?"
NOT_SHELLFISH = r"oyster mushrooms?"
VEGAN_VERSION = r"\bvegan [\w-]+( sauce)?"  # "vegan butter", "vegan Worcestershire sauce" contain no animal products
# a title like "Vegan Chicken Nuggets" names meat that isn't there
MEAT_FREE_TITLE = r"\b(vegan|vegetarian|meatless|tofu|seitan|plant-based|mock|faux|veggie)\b"


def found(pattern: str, text: str, ignore: str = "") -> bool:
    """True if the pattern appears in the text after removing the 'ignore' phrases."""
    if ignore:
        text = re.sub(ignore, " ", text)
    return re.search(pattern, text) is not None


def diet_and_allergens(title: str, ingredients: list) -> pd.Series:
    # title + all ingredient lines as one lower-case text. The title counts too, because some ingredient lists
    # in the dataset are incomplete: "Pumpkin Bars with Cream Cheese Frosting" lists no ingredients for the frosting.
    text = re.sub(VEGAN_VERSION, " ", (title + " ; " + " ; ".join(ingredients)).lower())
    meat_free = re.search(MEAT_FREE_TITLE, title.lower()) is not None
    meat = found(MEAT, text) and not meat_free
    fish = found(FISH, text) and not meat_free
    shellfish = found(SHELLFISH, text, NOT_SHELLFISH) and not meat_free
    dairy, egg = found(DAIRY, text, NOT_DAIRY), found(EGG, text, NOT_EGG)

    # diet: the strictest diet the dish still suits (same levels as logic.DIET_LEVEL)
    if meat:
        diet = "meat"
    elif fish or shellfish:
        diet = "pesce"
    elif dairy or egg or found(OTHER_ANIMAL, text):
        diet = "veg"
    else:
        diet = "vegan"

    # allergens: the same names as in views/flatmates.py, because logic.blockers() compares them
    checks = {"Gluten": found(GLUTEN, text, NOT_GLUTEN), "Lactose": dairy, "Egg": egg,
              "Nuts": found(NUTS, text, NOT_NUTS), "Soy": found(SOY, text), "Fish": fish,
              "Shellfish": shellfish, "Sesame": found(SESAME, text)}
    allergens = ",".join(name for name, yes in checks.items() if yes)
    return pd.Series({"diet": diet, "allergens": allergens})


# ---------- 4. read, merge duplicates, build the table ----------
src = sys.argv[1] if len(sys.argv) > 1 else "1_Recipe_csv.csv"
raw = pd.read_csv(src)

# The Kaggle file lists the same recipe once per category (62,126 rows, about 25,000 recipes).
# Collect all categories of a recipe first, then keep one row per recipe title.
raw["cats"] = raw[["category", "subcategory"]].values.tolist()          # both columns as one list per row
cats = raw.groupby("recipe_title")["cats"].sum().map(lambda c: sorted(set(c)))  # all categories, no duplicates
recipes = raw.drop_duplicates("recipe_title").set_index("recipe_title")
recipes["cats"] = cats
recipes = recipes[~recipes["cats"].map(lambda c: any("pet food" in x.lower() for x in c))]  # dog treats are no dinner
recipes = recipes.reset_index()

ingredients = recipes["ingredients"].map(json.loads)  # the CSV stores lists as JSON text: '["1 egg", "salt"]'
steps = recipes["directions"].map(json.loads)

# tags = categories shared by at least MIN_TAG_COUNT recipes, without ones that say nothing about the dish
counts = recipes["cats"].explode().value_counts()
NOT_TAGS = r"^(allrecipes|chef john)|^(main dishes|dinner|lunch|desserts|side dishes|appetizers and snacks|soup|drinks)$"
common = {c for c, n in counts.items() if n >= MIN_TAG_COUNT and not re.search(NOT_TAGS, c.lower())}

new = pd.DataFrame({
    "id": [f"r-{i}" for i in range(1, len(recipes) + 1)],
    "name": recipes["recipe_title"],
    "course": [course_of(c, t) for c, t in zip(recipes["cats"], recipes["recipe_title"])],
    "cuisine": recipes["cats"].map(cuisine_of),
    "tags": recipes["cats"].map(lambda cs: ",".join(c.lower() for c in cs if c in common)),
    "description": recipes["description"],
    # the app splits ingredients at "; " and steps at " | ", so those characters must not appear inside an entry
    "ingredients": ingredients.map(lambda items: "; ".join(i.strip().replace(";", ",") for i in items)),
    "steps": steps.map(lambda items: " | ".join(s.strip().replace("|", "/") for s in items)),
})
estimated = pd.DataFrame([diet_and_allergens(t, i) for t, i in zip(recipes["recipe_title"], ingredients)])
new.insert(4, "diet", estimated["diet"].values)        # insert() puts the column at a fixed position
new.insert(5, "allergens", estimated["allergens"].values)

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "recipes.csv.gz")
new.to_csv(out, index=False, compression="gzip")  # gzip: much smaller file, pandas reads it directly
print(f"{len(new)} recipes, {len(common)} tags -> {out}")
print(new["course"].value_counts().to_string())
