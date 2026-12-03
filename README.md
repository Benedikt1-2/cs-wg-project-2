# WG Organizer

A Streamlit app for a flat share: split costs fairly, organise chores and shopping, and find dishes everyone at home can eat. It learns from your ratings what each flatmate likes.

## Run it

You need Python 3.10 or newer.

```bash
git clone https://github.com/Benedikt1-2/cs-wg-project-2.git
cd cs-wg-project-2
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Tests for the money and cooking rules: `python -m pytest`

## How it covers the requirements

| Requirement | Where |
|---|---|
| Data via API / database | ECB exchange rates via the Frankfurter API (`fx.py`), SQLite database (`db.py`), about 25,000 recipes from Kaggle (`data/recipes.csv.gz`) |
| Visualisation | Fair Split: spending per month and category, balances per person · Cooking: taste profile per flatmate (learned model weights) |
| User interaction | Every page: forms, filters, ratings, ticking off chores and items |
| Machine learning | `ml.py`: one ridge regression per flatmate predicts ratings from cuisine, diet and tags |

## Files

| File | Contents |
|---|---|
| `app.py` | Start page: first setup, "who's home today", navigation |
| `views/split.py` | Fair Split: expenses, charts, who pays whom |
| `views/house.py` | Cleaning rota and shopping list |
| `views/cooking.py` | Suggestions, ratings, what the model learned |
| `views/flatmates.py` | Food preferences, adding and removing flatmates |
| `logic.py` | Rules as plain functions: balances, settling up, rota, diet/allergy/dislike checks |
| `ml.py` | Machine learning |
| `fx.py` | Exchange rates |
| `db.py` | Database tables and helpers |
| `data/recipes.csv.gz` | 24,934 recipes from Kaggle (gzip-compressed CSV), see "Recipe data" |
| `tools/make_recipe_csv.py` | Builds `data/recipes.csv.gz` from the Kaggle file; the app doesn't run it |
| `tests/test_logic.py` | Tests for `logic.py` |

Data is stored in `wg.sqlite` next to `app.py`. There is no login.

## Recipe data

**Source:** [Recipes Dataset: 64k Dishes](https://www.kaggle.com/datasets/prashantsingh001/recipes-dataset-64k-dishes)
by Prashant Singh on Kaggle, licence CC0 (public domain), file `1_Recipe_csv.csv`.

The Kaggle file lists every recipe once per category (62,126 rows). `tools/make_recipe_csv.py` turns it into
`data/recipes.csv.gz` (24,934 recipes):

1. merges the rows of the same recipe and collects all its categories, and leaves out pet food;
2. works out **course** and **cuisine** from the categories (e.g. "Mexican Main Dishes" -> main, mexican) and keeps
   categories shared by at least 100 recipes as **tags**;
3. estimates **diet** and **allergens** from words in the title and ingredients (e.g. "chicken" -> meat, "flour" -> Gluten);
4. joins ingredients with `; ` and steps with ` | `, the format the app reads.

To rebuild the file: download the dataset from Kaggle, then run `python tools/make_recipe_csv.py path/to/1_Recipe_csv.csv`.

Diet, allergens, course and cuisine are estimates: the dataset doesn't contain them, and some of its ingredient lists are
incomplete. The cooking page says so. Most recipes have no clear cuisine and are labelled "other".

## Design

Colours and fonts are set in `.streamlit/config.toml`: a warm cream background, a sage-green sidebar and HSG green
for buttons and highlights. The fonts (Nunito, Fraunces) are loaded from Google Fonts.

## Use of AI

We used AI (Claude by Anthropic) throughout the project as a sparring partner and to review our code.
Where code was written by AI alone, it is marked separately here:

- `tools/make_recipe_csv.py`: the whole script that builds the recipe file from the Kaggle dataset
- `logic.py`, section "Shopping list", and `add_to_shopping()` in `db.py`: merging the same products on the shopping list
- `views/cooking.py`: loading the recipe file, the course filter and showing the recipe descriptions
- `.streamlit/config.toml`: the colour theme
- the explanatory comments in the code
