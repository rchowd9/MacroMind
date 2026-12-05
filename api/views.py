import hmac
import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from typing import Any, Callable, Literal, overload

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from api.models import (
    BodyMeasurement,
    Food,
    Goal,
    MealEntry,
    MealTemplate,
    MealTemplateItem,
    Recipe,
    RecipeIngredient,
    UserProfile,
    WeeklyCalorieGoal,
    WaterEntry,
    WorkoutEntry,
)


@overload
def api_endpoint(
    view: Callable[..., JsonResponse], *, profile_scoped: bool = True
) -> Callable[..., JsonResponse]: ...


@overload
def api_endpoint(
    view: None = None, *, profile_scoped: bool = True
) -> Callable[[Callable[..., JsonResponse]], Callable[..., JsonResponse]]: ...


def api_endpoint(
    view: Callable[..., JsonResponse] | None = None,
    *,
    profile_scoped: bool = True,
) -> (
    Callable[..., JsonResponse]
    | Callable[[Callable[..., JsonResponse]], Callable[..., JsonResponse]]
):
    def decorate(endpoint: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
        @csrf_exempt
        @wraps(endpoint)
        def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
            configured_token = settings.MACROMIND_API_TOKEN
            if not configured_token:
                return JsonResponse(
                    {"error": "The backend API token is not configured."}, status=503
                )
            supplied_token = request.headers.get("Authorization", "")
            expected_token = f"Bearer {configured_token}"
            if not hmac.compare_digest(supplied_token, expected_token):
                return JsonResponse({"error": "A valid bearer token is required."}, status=401)
            if profile_scoped:
                raw_profile_id = request.GET.get("profile_id")
                if raw_profile_id is None:
                    profile = UserProfile.objects.order_by("pk").first()
                else:
                    try:
                        profile_id = int(raw_profile_id)
                    except ValueError:
                        return JsonResponse({"error": "profile_id must be a positive integer."}, status=400)
                    if profile_id <= 0:
                        return JsonResponse({"error": "profile_id must be a positive integer."}, status=400)
                    profile = UserProfile.objects.filter(pk=profile_id).first()
                if profile is None:
                    return JsonResponse({"error": "Profile not found."}, status=404)
                request.META["MACROMIND_PROFILE"] = profile
            return endpoint(request, *args, **kwargs)

        return wrapped

    return decorate(view) if view is not None else decorate


def request_profile(request: HttpRequest) -> UserProfile:
    profile = request.META.get("MACROMIND_PROFILE")
    if not isinstance(profile, UserProfile):
        raise RuntimeError("The request does not have an active profile.")
    return profile


def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


def food_data(food: Food) -> dict[str, Any]:
    return {
        "id": food.id,
        "name": food.name,
        "serving_label": food.serving_label,
        "serving_size_grams": (
            float(food.serving_size_grams)
            if food.serving_size_grams is not None
            else None
        ),
        "calories_per_100g": float(food.calories_per_100g),
        "protein_per_100g": float(food.protein_per_100g),
        "carbs_per_100g": float(food.carbs_per_100g),
        "fats_per_100g": float(food.fats_per_100g),
        "fiber_per_100g": float(food.fiber_per_100g),
        "sugar_per_100g": float(food.sugar_per_100g),
        "sodium_mg_per_100g": float(food.sodium_mg_per_100g),
    }


def goal_data(goal: Goal) -> dict[str, int]:
    return {
        "calorie_goal": goal.calorie_goal,
        "protein_goal": goal.protein_goal,
        "carbs_goal": goal.carbs_goal,
        "fats_goal": goal.fats_goal,
    }


def profile_data(profile: UserProfile) -> dict[str, Any]:
    return {
        "id": profile.id,
        "name": profile.name,
        "weight_kg": float(profile.weight_kg) if profile.weight_kg is not None else None,
        "height_cm": float(profile.height_cm) if profile.height_cm is not None else None,
    }


def meal_data(meal: MealEntry) -> dict[str, Any]:
    factor = meal.quantity_grams / Decimal("100")
    food = meal.food
    return {
        "id": meal.id,
        "date": meal.date.isoformat(),
        "quantity_grams": float(meal.quantity_grams),
        "food": food_data(food),
        "totals": {
            "calories": float(food.calories_per_100g * factor),
            "protein": float(food.protein_per_100g * factor),
            "carbs": float(food.carbs_per_100g * factor),
            "fats": float(food.fats_per_100g * factor),
            "fiber": float(food.fiber_per_100g * factor),
            "sugar": float(food.sugar_per_100g * factor),
            "sodium_mg": float(food.sodium_mg_per_100g * factor),
        },
    }


def parse_body(request: HttpRequest) -> dict[str, Any]:
    try:
        value = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("Request body must be valid JSON.") from error
    if not isinstance(value, dict):
        raise ValueError("Request body must be a JSON object.")
    return value


def decimal_value(data: dict[str, Any], field: str, *, minimum: Decimal = Decimal("0")) -> Decimal:
    try:
        value = Decimal(str(data[field]))
    except (KeyError, InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"{field} must be a number.") from error
    if not value.is_finite() or value < minimum:
        raise ValueError(f"{field} must be at least {minimum}.")
    return value


@overload
def integer_value(
    data: dict[str, Any],
    field: str,
    *,
    minimum: int = 1,
    maximum: int | None = None,
    optional: Literal[False] = False,
) -> int: ...


@overload
def integer_value(
    data: dict[str, Any],
    field: str,
    *,
    minimum: int = 1,
    maximum: int | None = None,
    optional: Literal[True],
) -> int | None: ...


def integer_value(
    data: dict[str, Any],
    field: str,
    *,
    minimum: int = 1,
    maximum: int | None = None,
    optional: bool = False,
) -> int | None:
    if optional:
        raw_value = data.get(field)
    else:
        try:
            raw_value = data[field]
        except KeyError as error:
            raise ValueError(f"{field} is required.") from error
    if optional and raw_value in (None, ""):
        return None
    if isinstance(raw_value, bool) or not str(raw_value).isdigit():
        raise ValueError(f"{field} must be a whole number.")
    value = int(raw_value)
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"between {minimum} and {maximum}" if maximum is not None else f"at least {minimum}"
        raise ValueError(f"{field} must be {bound}.")
    return value


def date_range(request: HttpRequest) -> tuple[date, date] | JsonResponse:
    if "start_date" in request.GET or "end_date" in request.GET:
        raw_start = request.GET.get("start_date", "")
        raw_end = request.GET.get("end_date", "")
        if not raw_start or not raw_end:
            return JsonResponse(
                {"error": "Both start_date and end_date are required."}, status=400
            )
        try:
            start_date = date.fromisoformat(raw_start)
            end_date = date.fromisoformat(raw_end)
        except ValueError:
            return JsonResponse(
                {"error": "start_date and end_date must use YYYY-MM-DD format."},
                status=400,
            )
        if start_date > end_date:
            return JsonResponse(
                {"error": "start_date must be on or before end_date."}, status=400
            )
        return start_date, end_date

    raw_date = request.GET.get("date", date.today().isoformat())
    try:
        tracking_date = date.fromisoformat(raw_date)
    except ValueError:
        return JsonResponse({"error": "date must use YYYY-MM-DD format."}, status=400)
    return tracking_date, tracking_date


def water_entry_data(entry: WaterEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "date": entry.date.isoformat(),
        "amount_ml": entry.amount_ml,
        "created_at": entry.created_at.isoformat(),
    }


def workout_data(workout: WorkoutEntry) -> dict[str, Any]:
    return {
        "id": workout.id,
        "date": workout.date.isoformat(),
        "name": workout.name,
        "duration_minutes": workout.duration_minutes,
        "calories_burned": workout.calories_burned,
        "notes": workout.notes,
        "created_at": workout.created_at.isoformat(),
    }


def body_measurement_data(measurement: BodyMeasurement) -> dict[str, Any]:
    return {
        "id": measurement.id,
        "date": measurement.date.isoformat(),
        "weight_kg": float(measurement.weight_kg),
        "waist_cm": float(measurement.waist_cm) if measurement.waist_cm is not None else None,
        "body_fat_percentage": (
            float(measurement.body_fat_percentage)
            if measurement.body_fat_percentage is not None
            else None
        ),
        "notes": measurement.notes,
    }


@api_endpoint
def foods(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        return JsonResponse(
            [food_data(food) for food in Food.objects.filter(profile=profile)],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required.")
        serving_label = str(data.get("serving_label", "")).strip()
        raw_serving_size = data.get("serving_size_grams")
        serving_size = (
            decimal_value(data, "serving_size_grams", minimum=Decimal("0.01"))
            if raw_serving_size not in (None, "")
            else None
        )
        if bool(serving_label) != (serving_size is not None):
            raise ValueError(
                "serving_label and serving_size_grams must be provided together."
            )
        food = Food.objects.create(
            profile=profile,
            name=name.strip(),
            serving_label=serving_label,
            serving_size_grams=serving_size,
            calories_per_100g=decimal_value(data, "calories_per_100g"),
            protein_per_100g=decimal_value(data, "protein_per_100g"),
            carbs_per_100g=decimal_value(data, "carbs_per_100g"),
            fats_per_100g=decimal_value(data, "fats_per_100g"),
            fiber_per_100g=decimal_value(data, "fiber_per_100g") if "fiber_per_100g" in data else Decimal("0"),
            sugar_per_100g=decimal_value(data, "sugar_per_100g") if "sugar_per_100g" in data else Decimal("0"),
            sodium_mg_per_100g=decimal_value(data, "sodium_mg_per_100g") if "sodium_mg_per_100g" in data else Decimal("0"),
        )
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except IntegrityError:
        return JsonResponse({"error": "A food with that name already exists in this profile."}, status=400)
    return JsonResponse(food_data(food), status=201)


@api_endpoint
def goal(request: HttpRequest) -> JsonResponse:
    current_goal, _ = Goal.objects.get_or_create(profile=request_profile(request))
    if request.method == "GET":
        return JsonResponse(goal_data(current_goal))
    if request.method != "PUT":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        values = {
            "calorie_goal": data["calorie_goal"],
            "protein_goal": data["protein_goal"],
            "carbs_goal": data["carbs_goal"],
            "fats_goal": data["fats_goal"],
        }
        for field, value in values.items():
            if isinstance(value, bool) or not str(value).isdigit() or int(value) <= 0:
                raise ValueError(f"{field} must be a positive whole number.")
        for field, value in values.items():
            setattr(current_goal, field, int(value))
        current_goal.save()
    except (KeyError, ValueError) as error:
        return JsonResponse({"error": str(error)}, status=400)
    return JsonResponse(goal_data(current_goal))


@api_endpoint(profile_scoped=False)
def profiles(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse(
            [profile_data(item) for item in UserProfile.objects.all()],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required.")
        with transaction.atomic():
            new_profile = UserProfile.objects.create(name=name.strip())
            Goal.objects.create(profile=new_profile)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except IntegrityError:
        return JsonResponse({"error": "A profile with that name already exists."}, status=400)
    return JsonResponse(profile_data(new_profile), status=201)


@api_endpoint
def profile(request: HttpRequest) -> JsonResponse:
    current_profile = request_profile(request)
    if request.method == "GET":
        return JsonResponse(profile_data(current_profile))
    if request.method != "PUT":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        weight = decimal_value(data, "weight_kg", minimum=Decimal("1"))
        height = decimal_value(data, "height_cm", minimum=Decimal("1"))
        if weight > Decimal("500"):
            raise ValueError("weight_kg must be at most 500.")
        if height > Decimal("300"):
            raise ValueError("height_cm must be at most 300.")
        current_profile.weight_kg = weight
        current_profile.height_cm = height
        current_profile.save()
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    return JsonResponse(profile_data(current_profile))


@api_endpoint
def meals(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        if "start_date" in request.GET or "end_date" in request.GET:
            raw_start = request.GET.get("start_date", "")
            raw_end = request.GET.get("end_date", "")
            if not raw_start or not raw_end:
                return JsonResponse(
                    {"error": "Both start_date and end_date are required."}, status=400
                )
            try:
                start_date = date.fromisoformat(raw_start)
                end_date = date.fromisoformat(raw_end)
            except ValueError:
                return JsonResponse(
                    {"error": "start_date and end_date must use YYYY-MM-DD format."},
                    status=400,
                )
            if start_date > end_date:
                return JsonResponse(
                    {"error": "start_date must be on or before end_date."}, status=400
                )
            entries = MealEntry.objects.filter(
                profile=request_profile(request),
                date__range=(start_date, end_date)
            ).select_related("food")
            return JsonResponse([meal_data(meal) for meal in entries], safe=False)

        raw_date = request.GET.get("date", date.today().isoformat())
        try:
            tracking_date = date.fromisoformat(raw_date)
        except ValueError:
            return JsonResponse({"error": "date must use YYYY-MM-DD format."}, status=400)
        return JsonResponse(
            [
                meal_data(meal)
                for meal in MealEntry.objects.filter(
                    profile=request_profile(request),
                    date=tracking_date,
                ).select_related("food")
            ],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        if "items" in data:
            items = data["items"]
            if not isinstance(items, list) or not items or len(items) > 20:
                raise ValueError("Provide between 1 and 20 meal items.")
            tracking_date = date.fromisoformat(str(data["date"]))
            created_meals = []
            with transaction.atomic():
                for item in items:
                    if not isinstance(item, dict):
                        raise ValueError("Each meal item must be an object.")
                    food = Food.objects.get(
                        pk=int(item["food_id"]),
                        profile=request_profile(request),
                    )
                    quantity = decimal_value(
                        item, "quantity_grams", minimum=Decimal("0.01")
                    )
                    created_meals.append(
                        MealEntry.objects.create(
                            profile=request_profile(request),
                            food=food,
                            date=tracking_date,
                            quantity_grams=quantity,
                        )
                    )
            return JsonResponse(
                [meal_data(meal) for meal in created_meals], safe=False, status=201
            )

        food = Food.objects.get(
            pk=int(data["food_id"]),
            profile=request_profile(request),
        )
        tracking_date = date.fromisoformat(str(data["date"]))
        quantity = decimal_value(data, "quantity_grams", minimum=Decimal("0.01"))
        meal = MealEntry.objects.create(
            profile=request_profile(request),
            food=food,
            date=tracking_date,
            quantity_grams=quantity,
        )
    except (KeyError, TypeError, ValueError, Food.DoesNotExist, InvalidOperation) as error:
        return JsonResponse({"error": "Provide a valid food_id, date, and positive quantity_grams."}, status=400)
    return JsonResponse(meal_data(meal), status=201)


@api_endpoint
def food_detail(request: HttpRequest, food_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        food = Food.objects.get(pk=food_id, profile=request_profile(request))
    except Food.DoesNotExist:
        return JsonResponse({"error": "Food not found."}, status=404)
    if food.meal_entries.exists() or food.template_items.exists() or food.recipe_ingredients.exists():
        return JsonResponse(
            {"error": "This food is used by logged meals, meal templates, or recipes and cannot be deleted."},
            status=409,
        )
    food.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def meal_detail(request: HttpRequest, meal_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        meal = MealEntry.objects.get(pk=meal_id, profile=request_profile(request))
    except MealEntry.DoesNotExist:
        return JsonResponse({"error": "Meal entry not found."}, status=404)
    meal.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def weekly_calorie_goal(request: HttpRequest) -> JsonResponse:
    raw_week_start = request.GET.get("week_start") if request.method == "GET" else None
    if request.method == "PUT":
        try:
            data = parse_body(request)
            raw_week_start = data["week_start"]
            calorie_goal = data["calorie_goal"]
            if isinstance(calorie_goal, bool) or not str(calorie_goal).isdigit() or int(calorie_goal) <= 0:
                raise ValueError("calorie_goal must be a positive whole number.")
        except (KeyError, ValueError) as error:
            return JsonResponse({"error": str(error)}, status=400)
    if not raw_week_start:
        return JsonResponse({"error": "week_start is required."}, status=400)
    try:
        week_start = date.fromisoformat(str(raw_week_start))
    except ValueError:
        return JsonResponse({"error": "week_start must use YYYY-MM-DD format."}, status=400)
    week_start -= timedelta(days=week_start.weekday())

    if request.method == "GET":
        weekly_goal = WeeklyCalorieGoal.objects.filter(
            profile=request_profile(request),
            week_start=week_start,
        ).first()
        if weekly_goal is None:
            daily_goal, _ = Goal.objects.get_or_create(profile=request_profile(request))
            return JsonResponse(
                {
                    "week_start": week_start.isoformat(),
                    "calorie_goal": daily_goal.calorie_goal * 7,
                }
            )
        return JsonResponse(
            {
                "week_start": weekly_goal.week_start.isoformat(),
                "calorie_goal": weekly_goal.calorie_goal,
            }
        )
    if request.method != "PUT":
        return JsonResponse({"error": "Method not allowed."}, status=405)

    weekly_goal, _ = WeeklyCalorieGoal.objects.update_or_create(
        profile=request_profile(request),
        week_start=week_start,
        defaults={"calorie_goal": int(calorie_goal)},
    )
    return JsonResponse(
        {
            "week_start": weekly_goal.week_start.isoformat(),
            "calorie_goal": weekly_goal.calorie_goal,
        }
    )


def meal_template_data(template: MealTemplate) -> dict[str, Any]:
    items = []
    calories = protein = carbs = fats = fiber = sugar = sodium_mg = 0.0
    for item in template.items.select_related("food"):
        factor = item.quantity_grams / Decimal("100")
        food = item.food
        item_calories = float(food.calories_per_100g * factor)
        item_protein = float(food.protein_per_100g * factor)
        item_carbs = float(food.carbs_per_100g * factor)
        item_fats = float(food.fats_per_100g * factor)
        item_fiber = float(food.fiber_per_100g * factor)
        item_sugar = float(food.sugar_per_100g * factor)
        item_sodium_mg = float(food.sodium_mg_per_100g * factor)
        calories += item_calories
        protein += item_protein
        carbs += item_carbs
        fats += item_fats
        fiber += item_fiber
        sugar += item_sugar
        sodium_mg += item_sodium_mg
        items.append(
            {
                "food": food_data(food),
                "quantity_grams": float(item.quantity_grams),
            }
        )
    return {
        "id": template.id,
        "name": template.name,
        "items": items,
        "totals": {
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fats": fats,
            "fiber": fiber,
            "sugar": sugar,
            "sodium_mg": sodium_mg,
        },
    }


def recipe_data(recipe: Recipe) -> dict[str, Any]:
    ingredients = []
    totals = {
        "calories": 0.0,
        "protein": 0.0,
        "carbs": 0.0,
        "fats": 0.0,
        "fiber": 0.0,
        "sugar": 0.0,
        "sodium_mg": 0.0,
    }
    for ingredient in recipe.ingredients.select_related("food"):
        factor = ingredient.quantity_grams / Decimal("100")
        food = ingredient.food
        ingredients.append(
            {
                "food": food_data(food),
                "quantity_grams": float(ingredient.quantity_grams),
            }
        )
        totals["calories"] += float(food.calories_per_100g * factor)
        totals["protein"] += float(food.protein_per_100g * factor)
        totals["carbs"] += float(food.carbs_per_100g * factor)
        totals["fats"] += float(food.fats_per_100g * factor)
        totals["fiber"] += float(food.fiber_per_100g * factor)
        totals["sugar"] += float(food.sugar_per_100g * factor)
        totals["sodium_mg"] += float(food.sodium_mg_per_100g * factor)
    return {
        "id": recipe.id,
        "name": recipe.name,
        "instructions": recipe.instructions,
        "servings": recipe.servings,
        "ingredients": ingredients,
        "totals": totals,
        "per_serving": {
            nutrient: amount / recipe.servings
            for nutrient, amount in totals.items()
        },
    }


@api_endpoint
def recipes(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        saved_recipes = Recipe.objects.filter(profile=profile).prefetch_related(
            "ingredients__food"
        )
        return JsonResponse([recipe_data(recipe) for recipe in saved_recipes], safe=False)
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        name = data.get("name")
        instructions = data.get("instructions", "")
        items = data.get("ingredients")
        servings = data.get("servings", 1)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required.")
        if not isinstance(instructions, str):
            raise ValueError("instructions must be text.")
        if isinstance(servings, bool) or not str(servings).isdigit() or not 1 <= int(servings) <= 32767:
            raise ValueError("servings must be a positive whole number.")
        if not isinstance(items, list) or not items or len(items) > 20:
            raise ValueError("Provide between 1 and 20 recipe ingredients.")

        with transaction.atomic():
            recipe = Recipe.objects.create(
                profile=profile,
                name=name.strip(),
                instructions=instructions.strip(),
                servings=int(servings),
            )
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Each recipe ingredient must be an object.")
                food = Food.objects.get(
                    pk=int(item["food_id"]),
                    profile=profile,
                )
                quantity = decimal_value(item, "quantity_grams", minimum=Decimal("0.01"))
                RecipeIngredient.objects.create(
                    recipe=recipe,
                    food=food,
                    quantity_grams=quantity,
                )
    except Food.DoesNotExist:
        return JsonResponse(
            {"error": "A recipe ingredient references an unknown food in this profile."},
            status=400,
        )
    except IntegrityError:
        return JsonResponse(
            {"error": "A recipe with that name already exists in this profile."},
            status=400,
        )
    except (KeyError, TypeError, ValueError) as error:
        message = str(error) if str(error) else "Provide valid recipe ingredients."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse(recipe_data(recipe), status=201)


@api_endpoint
def recipe_detail(request: HttpRequest, recipe_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        recipe = Recipe.objects.get(
            pk=recipe_id,
            profile=request_profile(request),
        )
    except Recipe.DoesNotExist:
        return JsonResponse({"error": "Recipe not found."}, status=404)
    recipe.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def log_recipe(request: HttpRequest, recipe_id: int) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        tracking_date = date.fromisoformat(str(data["date"]))
        servings = decimal_value(data, "servings", minimum=Decimal("0.01"))
        if servings > Decimal("100"):
            raise ValueError("servings must be at most 100.")
        recipe = Recipe.objects.get(
            pk=recipe_id,
            profile=request_profile(request),
        )
        ingredients = list(recipe.ingredients.select_related("food"))
        if not ingredients:
            raise ValueError("A recipe must have at least one ingredient to be logged.")
        with transaction.atomic():
            meals = [
                MealEntry.objects.create(
                    profile=request_profile(request),
                    food=ingredient.food,
                    quantity_grams=ingredient.quantity_grams * servings,
                    date=tracking_date,
                )
                for ingredient in ingredients
            ]
    except Recipe.DoesNotExist:
        return JsonResponse({"error": "Recipe not found."}, status=404)
    except (KeyError, TypeError, ValueError, InvalidOperation) as error:
        message = str(error) if str(error) else "Provide a valid date and positive servings."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse([meal_data(meal) for meal in meals], safe=False, status=201)


@api_endpoint
def meal_templates(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        return JsonResponse(
            [
                meal_template_data(template)
                for template in MealTemplate.objects.filter(profile=profile)
            ],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        name = data.get("name")
        items = data.get("items")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required.")
        if not isinstance(items, list) or not items:
            raise ValueError("At least one template item is required.")

        with transaction.atomic():
            template = MealTemplate.objects.create(profile=profile, name=name.strip())
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Each template item must be an object.")
                food = Food.objects.get(
                    pk=int(item["food_id"]),
                    profile=profile,
                )
                quantity = decimal_value(item, "quantity_grams", minimum=Decimal("0.01"))
                MealTemplateItem.objects.create(
                    template=template,
                    food=food,
                    quantity_grams=quantity,
                )
    except Food.DoesNotExist:
        return JsonResponse({"error": "A template item references an unknown food."}, status=400)
    except IntegrityError:
        return JsonResponse(
            {"error": "A meal template with that name already exists in this profile."},
            status=400,
        )
    except (KeyError, TypeError, ValueError) as error:
        message = str(error) if str(error) else "Provide valid template items."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse(meal_template_data(template), status=201)


@api_endpoint
def meal_template_detail(request: HttpRequest, template_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        template = MealTemplate.objects.get(
            pk=template_id,
            profile=request_profile(request),
        )
    except MealTemplate.DoesNotExist:
        return JsonResponse({"error": "Meal template not found."}, status=404)
    template.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def water_entries(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        date_bounds = date_range(request)
        if isinstance(date_bounds, JsonResponse):
            return date_bounds
        return JsonResponse(
            [
                water_entry_data(entry)
                for entry in WaterEntry.objects.filter(
                    profile=profile, date__range=date_bounds
                )
            ],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        amount_ml = integer_value(data, "amount_ml")
        tracking_date = date.fromisoformat(str(data["date"]))
        entry = WaterEntry.objects.create(
            profile=profile,
            amount_ml=amount_ml,
            date=tracking_date,
        )
    except (KeyError, TypeError, ValueError) as error:
        message = str(error) if str(error) else "Provide a valid date and positive amount_ml."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse(water_entry_data(entry), status=201)


@api_endpoint
def water_entry_detail(request: HttpRequest, entry_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        entry = WaterEntry.objects.get(
            pk=entry_id, profile=request_profile(request)
        )
    except WaterEntry.DoesNotExist:
        return JsonResponse({"error": "Water entry not found."}, status=404)
    entry.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def workouts(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        date_bounds = date_range(request)
        if isinstance(date_bounds, JsonResponse):
            return date_bounds
        return JsonResponse(
            [
                workout_data(workout)
                for workout in WorkoutEntry.objects.filter(
                    profile=profile, date__range=date_bounds
                )
            ],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name is required.")
        duration_minutes = integer_value(
            data, "duration_minutes", maximum=1440
        )
        calories_burned = integer_value(
            data,
            "calories_burned",
            minimum=0,
            maximum=10000,
            optional=True,
        )
        notes = data.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError("notes must be text.")
        tracking_date = date.fromisoformat(str(data["date"]))
        workout = WorkoutEntry.objects.create(
            profile=profile,
            name=name.strip(),
            duration_minutes=duration_minutes,
            calories_burned=calories_burned,
            notes=notes.strip(),
            date=tracking_date,
        )
    except (KeyError, TypeError, ValueError) as error:
        message = str(error) if str(error) else "Provide valid workout details."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse(workout_data(workout), status=201)


@api_endpoint
def workout_detail(request: HttpRequest, workout_id: int) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        workout = WorkoutEntry.objects.get(
            pk=workout_id, profile=request_profile(request)
        )
    except WorkoutEntry.DoesNotExist:
        return JsonResponse({"error": "Workout not found."}, status=404)
    workout.delete()
    return JsonResponse({}, status=204)


@api_endpoint
def body_measurements(request: HttpRequest) -> JsonResponse:
    profile = request_profile(request)
    if request.method == "GET":
        date_bounds = date_range(request)
        if isinstance(date_bounds, JsonResponse):
            return date_bounds
        return JsonResponse(
            [
                body_measurement_data(measurement)
                for measurement in BodyMeasurement.objects.filter(
                    profile=profile, date__range=date_bounds
                )
            ],
            safe=False,
        )
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        data = parse_body(request)
        weight_kg = decimal_value(data, "weight_kg", minimum=Decimal("0.01"))
        if weight_kg > Decimal("500"):
            raise ValueError("weight_kg must be at most 500.")

        raw_waist = data.get("waist_cm")
        waist_cm = (
            decimal_value(data, "waist_cm", minimum=Decimal("0.01"))
            if raw_waist not in (None, "")
            else None
        )
        if waist_cm is not None and waist_cm > Decimal("300"):
            raise ValueError("waist_cm must be at most 300.")

        raw_body_fat = data.get("body_fat_percentage")
        body_fat = (
            decimal_value(data, "body_fat_percentage")
            if raw_body_fat not in (None, "")
            else None
        )
        if body_fat is not None and body_fat > Decimal("100"):
            raise ValueError("body_fat_percentage must be at most 100.")
        notes = data.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError("notes must be text.")
        tracking_date = date.fromisoformat(str(data["date"]))
        measurement = BodyMeasurement.objects.create(
            profile=profile,
            weight_kg=weight_kg,
            waist_cm=waist_cm,
            body_fat_percentage=body_fat,
            notes=notes.strip(),
            date=tracking_date,
        )
    except (KeyError, TypeError, ValueError) as error:
        message = str(error) if str(error) else "Provide valid measurement details."
        return JsonResponse({"error": message}, status=400)
    return JsonResponse(body_measurement_data(measurement), status=201)


@api_endpoint
def body_measurement_detail(
    request: HttpRequest, measurement_id: int
) -> JsonResponse:
    if request.method != "DELETE":
        return JsonResponse({"error": "Method not allowed."}, status=405)
    try:
        measurement = BodyMeasurement.objects.get(
            pk=measurement_id, profile=request_profile(request)
        )
    except BodyMeasurement.DoesNotExist:
        return JsonResponse({"error": "Body measurement not found."}, status=404)
    measurement.delete()
    return JsonResponse({}, status=204)
