import os
import csv
from io import StringIO
from datetime import date, timedelta

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from services.api_client import APIError, MacroMindAPI
from services.meal_parser import parse_meal_description
from services.recommendation_service import recommend_protein_foods


def setting(name: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(name, os.getenv(name, default)))
    except StreamlitSecretNotFoundError:
        return os.getenv(name, default)


st.set_page_config(page_title="MacroMind", page_icon="🥗", layout="wide")
st.markdown(
    """
    <style>
    [data-testid="stTabs"] [role="tablist"] {
        overflow-x: auto;
        flex-wrap: nowrap;
    }

    [data-testid="stTabs"] [role="tab"] {
        flex: 1 0 auto;
        min-width: max-content;
    }

    @media (max-width: 640px) {
        [data-testid="stAppViewContainer"] .main .block-container {
            max-width: 100%;
            padding: 1rem 0.75rem 3rem;
        }

        [data-testid="stHorizontalBlock"] {
            flex-wrap: wrap;
        }

        [data-testid="stHorizontalBlock"] [data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 100% !important;
        }

        [data-testid="stButton"] button,
        [data-testid="stFormSubmitButton"] button {
            width: 100%;
        }

        [data-testid="stNumberInput"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stSelectbox"] div {
            min-width: 0;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("MacroMind")
st.caption("Track nutrition, activity, hydration, and health progress in one place.")

api = MacroMindAPI(
    base_url=setting("MACROMIND_API_URL", "http://127.0.0.1:8000"),
    token=setting("MACROMIND_API_TOKEN"),
)

try:
    profiles = api.list_profiles()
except APIError as error:
    st.error(f"Could not load MacroMind profiles: {error}")
    st.info(
        "Start the Django backend with `python manage.py runserver` and configure "
        "`MACROMIND_API_URL` and `MACROMIND_API_TOKEN`."
    )
    st.stop()

if not profiles:
    st.error("No profiles are available.")
    st.stop()

profile_ids = [profile["id"] for profile in profiles]
profile_names = {profile["id"]: profile["name"] for profile in profiles}
if st.session_state.get("active_profile_id") not in profile_ids:
    st.session_state["active_profile_id"] = profile_ids[0]

with st.sidebar:
    st.header("Profiles")
    selected_profile_id = st.selectbox(
        "Active profile",
        profile_ids,
        format_func=lambda profile_id: profile_names[profile_id],
        key="active_profile_id",
    )
    with st.form("create_profile_form", clear_on_submit=True):
        new_profile_name = st.text_input("New profile name")
        create_profile = st.form_submit_button("Add profile", use_container_width=True)
    if create_profile:
        try:
            new_profile = api.create_profile(new_profile_name)
            st.session_state["active_profile_id"] = new_profile["id"]
            st.rerun()
        except APIError as error:
            st.error(f"Could not create profile: {error}")

if st.session_state.get("loaded_profile_id") != selected_profile_id:
    for key in list(st.session_state.keys()):
        if key not in {"active_profile_id", "loaded_profile_id"}:
            del st.session_state[key]
    st.session_state["loaded_profile_id"] = selected_profile_id

api.profile_id = selected_profile_id

try:
    goal = api.get_goal()
    profile = api.get_profile()
except APIError as error:
    st.error(f"Could not load MacroMind data: {error}")
    st.info(
        "Start the Django backend with `python manage.py runserver` and configure "
        "`MACROMIND_API_URL` and `MACROMIND_API_TOKEN`."
    )
    st.stop()

with st.sidebar:
    st.header("Daily plan")
    selected_date = st.date_input("Tracking date", value=date.today())
    with st.form("goal_form"):
        st.subheader("Daily goals")
        calorie_goal = st.number_input("Calories", min_value=1, max_value=10000, value=goal["calorie_goal"], step=50)
        protein_goal = st.number_input("Protein (g)", min_value=1, max_value=1000, value=goal["protein_goal"], step=5)
        carbs_goal = st.number_input("Carbohydrates (g)", min_value=1, max_value=1000, value=goal["carbs_goal"], step=5)
        fats_goal = st.number_input("Fat (g)", min_value=1, max_value=1000, value=goal["fats_goal"], step=5)
        save_goal = st.form_submit_button("Save daily goals", use_container_width=True)
    with st.form("profile_form"):
        st.subheader("Personal measurements")
        weight_kg = st.number_input(
            "Weight (kg)",
            min_value=1.0,
            max_value=500.0,
            value=profile["weight_kg"] or 70.0,
            step=0.1,
        )
        height_cm = st.number_input(
            "Height (cm)",
            min_value=1.0,
            max_value=300.0,
            value=profile["height_cm"] or 170.0,
            step=0.1,
        )
        save_profile = st.form_submit_button("Save measurements", use_container_width=True)
    with st.form("weekly_goal_form"):
        st.subheader("Weekly calorie budget")
        week_start = selected_date - timedelta(days=6)
        try:
            weekly_goal = api.get_weekly_calorie_goal(week_start)
        except APIError as error:
            st.error(f"Could not load weekly goal: {error}")
            weekly_goal = {"week_start": week_start.isoformat(), "calorie_goal": goal["calorie_goal"] * 7}
        weekly_calorie_goal = st.number_input(
            "Calories for 7-day period",
            min_value=1,
            max_value=70000,
            value=weekly_goal["calorie_goal"],
            step=500,
        )
        save_weekly_goal = st.form_submit_button("Save weekly calorie budget", use_container_width=True)

try:
    foods = api.list_foods()
    meals = api.list_meals(selected_date)
    week_start = selected_date - timedelta(days=6)
    weekly_meals = api.list_meals_between(week_start, selected_date)
    meal_templates = api.list_meal_templates()
    recipes = api.list_recipes()
    water_entries = api.list_water_entries(selected_date)
    workouts = api.list_workouts(selected_date)
    body_measurements = api.list_body_measurements(
        selected_date - timedelta(days=29), selected_date
    )
    weekly_goal = api.get_weekly_calorie_goal(week_start)
except APIError as error:
    st.error(f"Could not load MacroMind data: {error}")
    st.info(
        "Start the Django backend with `python manage.py runserver` and configure "
        "`MACROMIND_API_URL` and `MACROMIND_API_TOKEN`."
    )
    st.stop()

if save_goal:
    try:
        goal = api.update_goal(
            {
                "calorie_goal": calorie_goal,
                "protein_goal": protein_goal,
                "carbs_goal": carbs_goal,
                "fats_goal": fats_goal,
            }
        )
        st.sidebar.success("Daily goals saved.")
    except APIError as error:
        st.sidebar.error(f"Could not save goals: {error}")

if save_profile:
    try:
        profile = api.update_profile({"weight_kg": weight_kg, "height_cm": height_cm})
        st.sidebar.success("Personal measurements saved.")
    except APIError as error:
        st.sidebar.error(f"Could not save measurements: {error}")

if save_weekly_goal:
    try:
        weekly_goal = api.update_weekly_calorie_goal(week_start, int(weekly_calorie_goal))
        st.sidebar.success("Weekly calorie budget saved.")
    except APIError as error:
        st.sidebar.error(f"Could not save weekly goal: {error}")

with st.sidebar:
    st.caption(
        f"Current plan: {goal['calorie_goal']} kcal · "
        f"{goal['protein_goal']} g protein · {goal['carbs_goal']} g carbs · "
        f"{goal['fats_goal']} g fat"
    )

calories = sum(meal["totals"]["calories"] for meal in meals)
protein = sum(meal["totals"]["protein"] for meal in meals)
carbs = sum(meal["totals"]["carbs"] for meal in meals)
fats = sum(meal["totals"]["fats"] for meal in meals)
fiber = sum(meal["totals"]["fiber"] for meal in meals)
sugar = sum(meal["totals"]["sugar"] for meal in meals)
sodium_mg = sum(meal["totals"]["sodium_mg"] for meal in meals)
remaining = goal["calorie_goal"] - calories
protein_remaining = goal["protein_goal"] - protein
protein_recommendations = recommend_protein_foods(
    foods,
    calories_remaining=max(remaining, 0),
    protein_remaining=max(protein_remaining, 0),
)

calorie_col, protein_col, carbs_col, fats_col = st.columns(4)
calorie_col.metric(
    "Calories",
    f"{calories:,.0f} kcal",
    f"{remaining:,.0f} kcal remaining" if remaining >= 0 else f"{abs(remaining):,.0f} kcal over",
)
protein_col.metric("Protein", f"{protein:.1f} g", f"of {goal['protein_goal']} g")
carbs_col.metric("Carbohydrates", f"{carbs:.1f} g", f"of {goal['carbs_goal']} g")
fats_col.metric("Fat", f"{fats:.1f} g", f"of {goal['fats_goal']} g")
st.progress(min(calories / goal["calorie_goal"], 1.0), text="Daily calorie goal")
if calories > goal["calorie_goal"]:
    st.warning(
        f"Daily calorie limit exceeded by "
        f"{calories - goal['calorie_goal']:,.0f} kcal."
    )
fiber_col, sugar_col, sodium_col = st.columns(3)
fiber_col.metric("Fiber", f"{fiber:.1f} g")
sugar_col.metric("Sugar", f"{sugar:.1f} g")
sodium_col.metric("Sodium", f"{sodium_mg:,.0f} mg")

log_tab, foods_tab, meals_tab, templates_tab, recipes_tab, insights_tab, activity_tab = st.tabs(
    [
        "Log food",
        "Food library",
        "Today's meals",
        "Meal templates",
        "Recipes",
        "Weekly insights",
        "Health & activity",
    ]
)

with log_tab:
    st.subheader("Add food to your day")
    st.markdown("#### Describe a meal")
    st.caption(
        "Portions are estimates based on saved foods. Review the nutrition before logging."
    )
    with st.form("parse_meal_form"):
        meal_description = st.text_input(
            "Meal description",
            placeholder="1 bowl daal, 2 cups rice",
        )
        estimate_meal = st.form_submit_button("Estimate meal")
    if estimate_meal:
        try:
            st.session_state["meal_parse_preview"] = parse_meal_description(
                meal_description, foods
            )
        except ValueError as error:
            st.session_state.pop("meal_parse_preview", None)
            st.error(str(error))

    parsed_items = st.session_state.get("meal_parse_preview")
    if parsed_items:
        preview_rows = [
            {
                "Food": item["food"]["name"],
                "Estimated amount (g)": round(item["quantity_grams"]),
                "Calories": round(item["totals"]["calories"]),
                "Protein (g)": round(item["totals"]["protein"], 1),
                "Carbs (g)": round(item["totals"]["carbs"], 1),
                "Fat (g)": round(item["totals"]["fats"], 1),
            }
            for item in parsed_items
        ]
        st.dataframe(preview_rows, hide_index=True, use_container_width=True)
        if st.button("Log estimated meal", type="primary"):
            try:
                api.create_meals(
                    [
                        {
                            "food_id": item["food"]["id"],
                            "quantity_grams": item["quantity_grams"],
                        }
                        for item in parsed_items
                    ],
                    selected_date,
                )
                st.session_state.pop("meal_parse_preview", None)
                st.success(f"Added estimated meal to {selected_date.isoformat()}.")
                st.rerun()
            except APIError as error:
                st.error(f"Could not add estimated meal: {error}")

    st.markdown("#### Smart protein picks")
    if protein_recommendations:
        st.caption("Portions are sized to fit your remaining calorie and protein goals.")
        for recommendation in protein_recommendations:
            food = recommendation["food"]
            recommendation_col, action_col = st.columns([3, 1])
            recommendation_col.markdown(
                f"**{food['name']}** · {recommendation['quantity_grams']:.0f} g"
            )
            recommendation_col.caption(
                f"{recommendation['calories']:.0f} kcal · "
                f"{recommendation['protein']:.1f} g protein"
            )
            if action_col.button(
                "Log pick", key=f"recommend_{food['id']}", use_container_width=True
            ):
                try:
                    api.create_meal(
                        food["id"], recommendation["quantity_grams"], selected_date
                    )
                    st.success(f"Added {food['name']} to your day.")
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not add food: {error}")
    else:
        st.caption("Your calorie or protein goal is met, or no suitable foods are saved yet.")

    if foods:
        food_options = {food["name"]: food for food in foods}
        with st.form("log_food_form"):
            food_name = st.selectbox("Food", list(food_options))
            selected_food = food_options[food_name]
            if selected_food["serving_label"] and selected_food["serving_size_grams"]:
                serving_label = selected_food["serving_label"]
                serving_size_grams = selected_food["serving_size_grams"]
                portion_mode = st.radio(
                    "Portion",
                    options=["Serving", "Grams"],
                    horizontal=True,
                )
                if portion_mode == "Serving":
                    serving_count = st.number_input(
                        f"{serving_label} servings",
                        min_value=0.25,
                        max_value=100.0,
                        value=1.0,
                        step=0.25,
                    )
                    quantity = serving_count * serving_size_grams
                    st.caption(f"{serving_count:g} x {serving_label} = {quantity:g} g")
                else:
                    quantity = st.number_input(
                        "Amount (grams)",
                        min_value=1.0,
                        max_value=5000.0,
                        value=float(serving_size_grams),
                        step=10.0,
                    )
            else:
                quantity = st.number_input(
                    "Amount (grams)",
                    min_value=1.0,
                    max_value=5000.0,
                    value=100.0,
                    step=10.0,
                )
            add_meal = st.form_submit_button("Add to daily log", type="primary")
        if add_meal:
            try:
                api.create_meal(food_options[food_name]["id"], quantity, selected_date)
                st.success(f"Added {quantity:g} g of {food_name}.")
                st.rerun()
            except APIError as error:
                st.error(f"Could not add food: {error}")
    else:
        st.info("Add foods in the Food library tab before logging a meal.")

    st.subheader("Add a food")
    with st.form("create_food_form", clear_on_submit=True):
        new_name = st.text_input("Food name")
        serving_label_col, serving_grams_col = st.columns(2)
        new_serving_label = serving_label_col.text_input(
            "Serving label (optional)",
            placeholder="e.g. 1 cup, 1 banana",
        )
        new_serving_grams = serving_grams_col.number_input(
            "Serving size (grams)",
            min_value=0.0,
            max_value=5000.0,
            value=0.0,
            step=1.0,
        )
        food_col1, food_col2 = st.columns(2)
        new_calories = food_col1.number_input("Calories per 100 g", min_value=0.0, max_value=1000.0, value=100.0, step=1.0)
        new_protein = food_col2.number_input("Protein per 100 g (g)", min_value=0.0, max_value=100.0, value=5.0, step=0.5)
        new_carbs = food_col1.number_input("Carbohydrates per 100 g (g)", min_value=0.0, max_value=100.0, value=10.0, step=0.5)
        new_fats = food_col2.number_input("Fat per 100 g (g)", min_value=0.0, max_value=100.0, value=3.0, step=0.5)
        new_fiber = food_col1.number_input("Fiber per 100 g (g)", min_value=0.0, max_value=100.0, value=2.0, step=0.5)
        new_sugar = food_col2.number_input("Sugar per 100 g (g)", min_value=0.0, max_value=100.0, value=2.0, step=0.5)
        new_sodium = st.number_input("Sodium per 100 g (mg)", min_value=0.0, max_value=100000.0, value=100.0, step=10.0)
        create_food = st.form_submit_button("Save food")
    if create_food:
        try:
            api.create_food(
                {
                    "name": new_name,
                    "serving_label": new_serving_label,
                    "serving_size_grams": (
                        new_serving_grams if new_serving_grams > 0 else None
                    ),
                    "calories_per_100g": new_calories,
                    "protein_per_100g": new_protein,
                    "carbs_per_100g": new_carbs,
                    "fats_per_100g": new_fats,
                    "fiber_per_100g": new_fiber,
                    "sugar_per_100g": new_sugar,
                    "sodium_mg_per_100g": new_sodium,
                }
            )
            st.success(f"Saved {new_name}.")
            st.rerun()
        except APIError as error:
            st.error(f"Could not save food: {error}")

with foods_tab:
    st.subheader("Food library")
    st.caption("Nutrition values are per 100 g. Add or adjust foods to match your own labels.")
    if foods:
        for row_start in range(0, len(foods), 3):
            food_columns = st.columns(3)
            for column, food in zip(food_columns, foods[row_start : row_start + 3]):
                with column:
                    with st.container(border=True):
                        st.markdown(f"#### {food['name']}")
                        if food["serving_label"] and food["serving_size_grams"]:
                            st.caption(
                                f"{food['serving_label']} = "
                                f"{food['serving_size_grams']:g} g"
                            )
                        st.metric(
                            "Calories per 100 g",
                            f"{food['calories_per_100g']:,.0f} kcal",
                        )
                        protein_col, carbs_col, fats_col = st.columns(3)
                        protein_col.metric(
                            "Protein",
                            f"{food['protein_per_100g']:.1f} g",
                        )
                        carbs_col.metric(
                            "Carbs",
                            f"{food['carbs_per_100g']:.1f} g",
                        )
                        fats_col.metric(
                            "Fat",
                            f"{food['fats_per_100g']:.1f} g",
                        )
                        st.caption(
                            f"Fiber {food['fiber_per_100g']:.1f} g · "
                            f"Sugar {food['sugar_per_100g']:.1f} g · "
                            f"Sodium {food['sodium_mg_per_100g']:.0f} mg"
                        )
        st.subheader("Remove a food")
        removable_foods = {
            food["name"]: food
            for food in foods
        }
        if removable_foods:
            remove_name = st.selectbox(
                "Food to remove",
                list(removable_foods),
                key="remove_food_name",
            )
            if st.button("Delete unused food", type="secondary"):
                try:
                    api.delete_food(removable_foods[remove_name]["id"])
                    st.success(f"Removed {remove_name} from the food library.")
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not remove food: {error}")
        else:
            st.caption("No unused foods are available to remove.")
    else:
        st.info("Your food library is empty.")

with meals_tab:
    st.subheader(f"Meals for {selected_date:%B %d, %Y}")
    if not meals:
        st.info("Nothing logged for this day yet.")
    for meal in meals:
        with st.container(border=True):
            meal_col, nutrition_col, action_col = st.columns([3, 3, 1])
            meal_col.markdown(f"**{meal['food']['name']}**")
            meal_col.caption(f"{meal['quantity_grams']:g} g")
            meal_col.caption(
                f"{meal['totals']['calories']:.0f} kcal · "
                f"P {meal['totals']['protein']:.1f} g · "
                f"C {meal['totals']['carbs']:.1f} g · "
                f"F {meal['totals']['fats']:.1f} g · "
                f"Fiber {meal['totals']['fiber']:.1f} g · "
                f"Sugar {meal['totals']['sugar']:.1f} g · "
                f"Sodium {meal['totals']['sodium_mg']:.0f} mg"
            )
            if action_col.button("Remove", key=f"remove_{meal['id']}"):
                try:
                    api.delete_meal(meal["id"])
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not remove meal: {error}")

with templates_tab:
    st.subheader("Reusable meal templates")
    if "template_draft" not in st.session_state:
        st.session_state.template_draft = []

    if foods:
        food_options = {food["name"]: food for food in foods}
        draft_col, quantity_col = st.columns([3, 1])
        draft_food_name = draft_col.selectbox(
            "Food for template",
            list(food_options),
            key="template_draft_food",
        )
        draft_quantity = quantity_col.number_input(
            "Amount (grams)",
            min_value=1.0,
            max_value=5000.0,
            value=100.0,
            step=10.0,
            key="template_draft_quantity",
        )
        if st.button("Add item to draft", use_container_width=True):
            st.session_state.template_draft.append(
                {
                    "food_id": food_options[draft_food_name]["id"],
                    "quantity_grams": draft_quantity,
                    "name": draft_food_name,
                }
            )
            st.rerun()

    if st.session_state.template_draft:
        st.caption("Draft items")
        for index, item in enumerate(st.session_state.template_draft):
            draft_item_col, remove_draft_col = st.columns([4, 1])
            draft_item_col.markdown(f"{item['name']} — {item['quantity_grams']:g} g")
            if remove_draft_col.button("Remove", key=f"remove_template_draft_{index}"):
                st.session_state.template_draft.pop(index)
                st.rerun()

        template_name = st.text_input("Template name", key="template_name")
        if st.button("Save template", type="primary"):
            if not template_name.strip():
                st.error("Enter a template name.")
            else:
                try:
                    api.create_meal_template(
                        {
                            "name": template_name,
                            "items": [
                                {
                                    "food_id": item["food_id"],
                                    "quantity_grams": item["quantity_grams"],
                                }
                                for item in st.session_state.template_draft
                            ],
                        }
                    )
                    st.session_state.template_draft = []
                    st.success(f"Saved template {template_name}.")
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not save template: {error}")
    else:
        st.caption("Add at least one food item to create a template.")

    if meal_templates:
        st.divider()
        for template in meal_templates:
            with st.container(border=True):
                template_col, apply_col, delete_col = st.columns([3, 1, 1])
                template_col.markdown(f"**{template['name']}**")
                item_summary = ", ".join(
                    f"{item['food']['name']} {item['quantity_grams']:g} g"
                    for item in template["items"]
                )
                template_col.caption(
                    f"{item_summary} · {template['totals']['calories']:.0f} kcal · "
                    f"Fiber {template['totals']['fiber']:.1f} g · "
                    f"Sugar {template['totals']['sugar']:.1f} g · "
                    f"Sodium {template['totals']['sodium_mg']:.0f} mg"
                )
                if apply_col.button("Apply", key=f"apply_template_{template['id']}"):
                    try:
                        for item in template["items"]:
                            api.create_meal(
                                item["food"]["id"],
                                item["quantity_grams"],
                                selected_date,
                            )
                        st.success(f"Applied {template['name']} to {selected_date.isoformat()}.")
                        st.rerun()
                    except APIError as error:
                        st.error(f"Could not apply template: {error}")
                if delete_col.button("Delete", key=f"delete_template_{template['id']}"):
                    try:
                        api.delete_meal_template(template["id"])
                        st.success(f"Deleted template {template['name']}.")
                        st.rerun()
                    except APIError as error:
                        st.error(f"Could not delete template: {error}")
    else:
        st.info("No meal templates saved yet.")

with recipes_tab:
    st.subheader("Recipe library")
    st.caption(
        "Build recipes from foods in this profile. Nutrition is calculated from "
        "the ingredient quantities and divided by the recipe's serving count."
    )
    if "recipe_draft" not in st.session_state:
        st.session_state.recipe_draft = []

    if foods:
        food_options = {food["name"]: food for food in foods}
        draft_col, quantity_col = st.columns([3, 1])
        draft_food_name = draft_col.selectbox(
            "Food for recipe",
            list(food_options),
            key="recipe_draft_food",
        )
        draft_quantity = quantity_col.number_input(
            "Ingredient amount (g)",
            min_value=1.0,
            max_value=5000.0,
            value=100.0,
            step=10.0,
            key="recipe_draft_quantity",
        )
        if st.button("Add ingredient", key="add_recipe_ingredient"):
            st.session_state.recipe_draft.append(
                {
                    "food_id": food_options[draft_food_name]["id"],
                    "quantity_grams": draft_quantity,
                    "name": draft_food_name,
                }
            )
            st.rerun()
    else:
        st.info("Add foods to this profile's food library before creating a recipe.")

    if st.session_state.recipe_draft:
        st.caption("Recipe ingredients")
        for index, item in enumerate(st.session_state.recipe_draft):
            ingredient_col, remove_col = st.columns([4, 1])
            ingredient_col.markdown(
                f"{item['name']} — {item['quantity_grams']:g} g"
            )
            if remove_col.button("Remove", key=f"remove_recipe_draft_{index}"):
                st.session_state.recipe_draft.pop(index)
                st.rerun()

        with st.form("create_recipe_form", clear_on_submit=True):
            recipe_name = st.text_input("Recipe name")
            recipe_servings = st.number_input(
                "Number of servings",
                min_value=1,
                max_value=32767,
                value=1,
                step=1,
            )
            recipe_instructions = st.text_area("Instructions (optional)")
            save_recipe = st.form_submit_button("Save recipe", type="primary")
        if save_recipe:
            if not recipe_name.strip():
                st.error("Enter a recipe name.")
            else:
                try:
                    api.create_recipe(
                        {
                            "name": recipe_name,
                            "servings": recipe_servings,
                            "instructions": recipe_instructions,
                            "ingredients": [
                                {
                                    "food_id": item["food_id"],
                                    "quantity_grams": item["quantity_grams"],
                                }
                                for item in st.session_state.recipe_draft
                            ],
                        }
                    )
                    st.session_state.recipe_draft = []
                    st.success(f"Saved recipe {recipe_name}.")
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not save recipe: {error}")
    else:
        st.caption("Add at least one ingredient to create a recipe.")

    if recipes:
        st.divider()
        for recipe in recipes:
            with st.container(border=True):
                st.markdown(f"**{recipe['name']}**")
                st.caption(
                    f"{len(recipe['ingredients'])} ingredients · "
                    f"{recipe['servings']} servings per recipe"
                )
                st.caption(
                    f"Per serving: {recipe['per_serving']['calories']:.0f} kcal · "
                    f"P {recipe['per_serving']['protein']:.1f} g · "
                    f"C {recipe['per_serving']['carbs']:.1f} g · "
                    f"F {recipe['per_serving']['fats']:.1f} g"
                )
                st.caption(
                    ", ".join(
                        f"{item['food']['name']} {item['quantity_grams']:g} g"
                        for item in recipe["ingredients"]
                    )
                )
                if recipe["instructions"]:
                    st.caption(recipe["instructions"])

                servings_col, log_col, delete_col = st.columns([2, 1, 1])
                servings_to_log = servings_col.number_input(
                    "Servings to log",
                    min_value=0.01,
                    max_value=100.0,
                    value=1.0,
                    step=0.25,
                    key=f"log_recipe_servings_{recipe['id']}",
                )
                if log_col.button("Log recipe", key=f"log_recipe_{recipe['id']}"):
                    try:
                        api.log_recipe(
                            recipe["id"],
                            servings_to_log,
                            selected_date,
                        )
                        st.success(
                            f"Logged {servings_to_log:g} serving(s) of "
                            f"{recipe['name']} to {selected_date.isoformat()}."
                        )
                        st.rerun()
                    except APIError as error:
                        st.error(f"Could not log recipe: {error}")
                if delete_col.button("Delete", key=f"delete_recipe_{recipe['id']}"):
                    try:
                        api.delete_recipe(recipe["id"])
                        st.success(f"Deleted recipe {recipe['name']}.")
                        st.rerun()
                    except APIError as error:
                        st.error(f"Could not delete recipe: {error}")
    else:
        st.info("No recipes saved for this profile yet.")

with insights_tab:
    st.subheader(f"Daily calories and macros for {selected_date:%B %d}")
    daily_calorie_rows = [
        {"Measure": "Consumed", "Calories": calories},
        {"Measure": "Goal", "Calories": goal["calorie_goal"]},
    ]
    macro_calorie_rows = [
        {"Macro": "Protein", "Calories": protein * 4},
        {"Macro": "Carbohydrates", "Calories": carbs * 4},
        {"Macro": "Fat", "Calories": fats * 9},
    ]
    calorie_chart_col, macro_chart_col = st.columns(2)
    with calorie_chart_col:
        st.caption("Calories consumed compared with your daily goal")
        st.bar_chart(daily_calorie_rows, x="Measure", y="Calories")
    with macro_chart_col:
        st.caption("Estimated calories by macro (protein/carbs: 4 kcal/g; fat: 9 kcal/g)")
        st.bar_chart(macro_calorie_rows, x="Macro", y="Calories")

    st.divider()
    st.subheader(f"Seven-day nutrition trend through {selected_date:%B %d}")
    daily_totals = {
        (week_start + timedelta(days=offset)).isoformat(): {
            "calories": 0.0,
            "protein": 0.0,
            "carbs": 0.0,
            "fats": 0.0,
            "fiber": 0.0,
            "sugar": 0.0,
            "sodium_mg": 0.0,
        }
        for offset in range(7)
    }
    for meal in weekly_meals:
        day_totals = daily_totals[meal["date"]]
        for nutrient in day_totals:
            day_totals[nutrient] += meal["totals"][nutrient]

    trend_rows = [
        {
            "Date": date.fromisoformat(day).strftime("%a %b %d"),
            "Calories": totals["calories"],
            "Protein (g)": totals["protein"],
            "Carbs (g)": totals["carbs"],
            "Fat (g)": totals["fats"],
            "Fiber (g)": totals["fiber"],
            "Sugar (g)": totals["sugar"],
            "Sodium (mg)": totals["sodium_mg"],
        }
        for day, totals in daily_totals.items()
    ]
    average_calories = sum(row["Calories"] for row in trend_rows) / 7
    days_on_target = sum(
        row["Calories"] > 0 and row["Calories"] <= goal["calorie_goal"]
        for row in trend_rows
    )
    average_protein = sum(row["Protein (g)"] for row in trend_rows) / 7

    average_col, target_col, protein_average_col = st.columns(3)
    average_col.metric("Average calories / day", f"{average_calories:,.0f} kcal")
    target_col.metric("Days within calorie goal", f"{days_on_target} / 7")
    protein_average_col.metric("Average protein / day", f"{average_protein:.1f} g")
    weekly_calories = sum(row["Calories"] for row in trend_rows)
    weekly_remaining = weekly_goal["calorie_goal"] - weekly_calories
    weekly_col, weekly_remaining_col = st.columns(2)
    weekly_col.metric("Seven-day calories", f"{weekly_calories:,.0f} kcal")
    weekly_remaining_col.metric(
        "Weekly calorie budget",
        f"{abs(weekly_remaining):,.0f} kcal {'remaining' if weekly_remaining >= 0 else 'over'}",
    )
    st.progress(
        min(weekly_calories / weekly_goal["calorie_goal"], 1.0),
        text=f"{weekly_calories:,.0f} of {weekly_goal['calorie_goal']:,.0f} kcal budgeted",
    )
    st.bar_chart(trend_rows, x="Date", y="Calories")
    st.dataframe(trend_rows, hide_index=True, use_container_width=True)

    csv_buffer = StringIO()
    csv_writer = csv.DictWriter(
        csv_buffer,
        fieldnames=[
            "Date",
            "Calories",
            "Protein (g)",
            "Carbs (g)",
            "Fat (g)",
            "Fiber (g)",
            "Sugar (g)",
            "Sodium (mg)",
        ],
    )
    csv_writer.writeheader()
    csv_writer.writerows(trend_rows)
    st.download_button(
        "Download seven-day report",
        data=csv_buffer.getvalue(),
        file_name=f"macromind_nutrition_{week_start.isoformat()}_{selected_date.isoformat()}.csv",
        mime="text/csv",
    )

with activity_tab:
    st.subheader(f"Health and activity for {selected_date:%B %d, %Y}")

    st.markdown("#### Hydration")
    total_water_ml = sum(entry["amount_ml"] for entry in water_entries)
    water_metric_col, water_form_col = st.columns([1, 2])
    water_metric_col.metric(
        "Water logged",
        f"{total_water_ml / 1000:.2f} L",
        f"{total_water_ml:,} mL",
    )
    with water_form_col.form("water_entry_form", clear_on_submit=True):
        amount_ml = st.number_input(
            "Amount (mL)", min_value=1, max_value=10000, value=250, step=250
        )
        log_water = st.form_submit_button("Log water", type="primary")
    if log_water:
        try:
            api.create_water_entry(int(amount_ml), selected_date)
            st.success(f"Logged {amount_ml:,} mL of water.")
            st.rerun()
        except APIError as error:
            st.error(f"Could not log water: {error}")
    if water_entries:
        for entry in water_entries:
            entry_col, action_col = st.columns([4, 1])
            entry_col.caption(f"{entry['amount_ml']:,} mL")
            if action_col.button("Remove", key=f"remove_water_{entry['id']}"):
                try:
                    api.delete_water_entry(entry["id"])
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not remove water entry: {error}")
    else:
        st.caption("No water logged for this day yet.")

    st.divider()
    st.markdown("#### Workouts")
    with st.form("workout_form", clear_on_submit=True):
        workout_name = st.text_input("Activity", placeholder="e.g. Strength training")
        workout_duration = st.number_input(
            "Duration (minutes)", min_value=1, max_value=1440, value=30, step=5
        )
        workout_calories = st.number_input(
            "Estimated calories burned (optional)",
            min_value=0,
            max_value=10000,
            value=0,
            step=25,
        )
        workout_notes = st.text_area("Notes (optional)")
        log_workout = st.form_submit_button("Save workout", type="primary")
    if log_workout:
        try:
            api.create_workout(
                {
                    "name": workout_name,
                    "duration_minutes": int(workout_duration),
                    "calories_burned": (
                        int(workout_calories) if workout_calories > 0 else None
                    ),
                    "notes": workout_notes,
                    "date": selected_date.isoformat(),
                }
            )
            st.success(f"Saved {workout_name}.")
            st.rerun()
        except APIError as error:
            st.error(f"Could not save workout: {error}")
    if workouts:
        for workout in workouts:
            workout_col, action_col = st.columns([5, 1])
            workout_col.markdown(
                f"**{workout['name']}** · {workout['duration_minutes']} min"
            )
            details = []
            if workout["calories_burned"] is not None:
                details.append(f"~{workout['calories_burned']} kcal")
            if workout["notes"]:
                details.append(workout["notes"])
            if details:
                workout_col.caption(" · ".join(details))
            if action_col.button("Remove", key=f"remove_workout_{workout['id']}"):
                try:
                    api.delete_workout(workout["id"])
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not remove workout: {error}")
    else:
        st.caption("No workouts logged for this day yet.")

    st.divider()
    st.markdown("#### Body measurements")
    st.caption("Record weight over time, plus optional waist and body-fat measurements.")
    latest_weight = (
        body_measurements[0]["weight_kg"]
        if body_measurements
        else profile["weight_kg"] or 70.0
    )
    with st.form("body_measurement_form", clear_on_submit=True):
        measurement_weight = st.number_input(
            "Weight (kg)", min_value=0.1, max_value=500.0, value=float(latest_weight), step=0.1
        )
        waist_col, body_fat_col = st.columns(2)
        measurement_waist = waist_col.number_input(
            "Waist (cm, optional)", min_value=0.0, max_value=300.0, value=0.0, step=0.5
        )
        measurement_body_fat = body_fat_col.number_input(
            "Body fat % (optional)", min_value=0.0, max_value=100.0, value=0.0, step=0.5
        )
        measurement_notes = st.text_input("Notes (optional)")
        save_measurement = st.form_submit_button("Save measurement", type="primary")
    if save_measurement:
        try:
            api.create_body_measurement(
                {
                    "weight_kg": measurement_weight,
                    "waist_cm": measurement_waist if measurement_waist > 0 else None,
                    "body_fat_percentage": (
                        measurement_body_fat if measurement_body_fat > 0 else None
                    ),
                    "notes": measurement_notes,
                    "date": selected_date.isoformat(),
                }
            )
            st.success("Body measurement saved.")
            st.rerun()
        except APIError as error:
            st.error(f"Could not save measurement: {error}")

    if body_measurements:
        chart_rows = [
            {"Date": item["date"], "Weight (kg)": item["weight_kg"]}
            for item in reversed(body_measurements)
        ]
        st.line_chart(chart_rows, x="Date", y="Weight (kg)")
        st.caption("Measurement history (last 30 days)")
        for measurement in body_measurements:
            measure_col, details_col, action_col = st.columns([2, 4, 1])
            measure_col.markdown(
                f"**{measurement['date']}** · {measurement['weight_kg']:.1f} kg"
            )
            details = []
            if measurement["waist_cm"] is not None:
                details.append(f"Waist {measurement['waist_cm']:.1f} cm")
            if measurement["body_fat_percentage"] is not None:
                details.append(f"Body fat {measurement['body_fat_percentage']:.1f}%")
            if measurement["notes"]:
                details.append(measurement["notes"])
            details_col.caption(" · ".join(details) if details else "No additional details")
            if action_col.button(
                "Remove", key=f"remove_measurement_{measurement['id']}"
            ):
                try:
                    api.delete_body_measurement(measurement["id"])
                    st.rerun()
                except APIError as error:
                    st.error(f"Could not remove measurement: {error}")
    else:
        st.caption("No body measurements recorded in this 30-day period.")
