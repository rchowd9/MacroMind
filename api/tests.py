import json

from django.test import TestCase, override_settings

from api.models import (
    BodyMeasurement,
    Food,
    MealEntry,
    MealTemplate,
    MealTemplateItem,
    Recipe,
    RecipeIngredient,
    UserProfile,
    WaterEntry,
    WorkoutEntry,
)
from services.meal_parser import parse_meal_description
from services.recommendation_service import recommend_protein_foods


@override_settings(MACROMIND_API_TOKEN="test-token")
class MacroMindAPITests(TestCase):
    def setUp(self) -> None:
        self.client.defaults["HTTP_AUTHORIZATION"] = "Bearer test-token"
        self.profile = UserProfile.objects.get(name="Default")
        self.food = Food.objects.create(
            profile=self.profile,
            name="Oats",
            calories_per_100g=389,
            protein_per_100g=16.9,
            carbs_per_100g=66.3,
            fats_per_100g=6.9,
            fiber_per_100g=10.6,
            sugar_per_100g=0.99,
            sodium_mg_per_100g=2,
        )

    def test_api_requires_token(self) -> None:
        self.client.defaults.pop("HTTP_AUTHORIZATION")
        response = self.client.get("/api/foods/")
        self.assertEqual(response.status_code, 401)

    def test_create_and_list_food(self) -> None:
        response = self.client.post(
            "/api/foods/",
            data=json.dumps(
                {
                    "name": "Apple",
                    "serving_label": "1 medium apple",
                    "serving_size_grams": 182,
                    "calories_per_100g": 52,
                    "protein_per_100g": 0.3,
                    "carbs_per_100g": 13.8,
                    "fats_per_100g": 0.2,
                    "fiber_per_100g": 2.4,
                    "sugar_per_100g": 10.4,
                    "sodium_mg_per_100g": 1,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["name"], "Apple")
        self.assertEqual(response.json()["serving_label"], "1 medium apple")
        self.assertEqual(response.json()["serving_size_grams"], 182)
        self.assertEqual(response.json()["fiber_per_100g"], 2.4)
        self.assertEqual(response.json()["sugar_per_100g"], 10.4)
        self.assertEqual(response.json()["sodium_mg_per_100g"], 1)
        self.assertEqual(len(self.client.get("/api/foods/").json()), 2)

    def test_profiles_isolate_foods_goals_and_meals(self) -> None:
        response = self.client.post(
            "/api/profiles/",
            data=json.dumps({"name": "Family"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        family_id = response.json()["id"]
        self.assertEqual(
            self.client.get(f"/api/foods/?profile_id={family_id}").json(),
            [],
        )

        payload = {
            "name": "Oats",
            "calories_per_100g": 400,
            "protein_per_100g": 17,
            "carbs_per_100g": 67,
            "fats_per_100g": 7,
        }
        response = self.client.post(
            f"/api/foods/?profile_id={family_id}",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        family_food_id = response.json()["id"]
        self.assertEqual(len(self.client.get("/api/foods/").json()), 1)

        response = self.client.put(
            f"/api/goal/?profile_id={family_id}",
            data=json.dumps(
                {
                    "calorie_goal": 2500,
                    "protein_goal": 160,
                    "carbs_goal": 260,
                    "fats_goal": 75,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/goal/").json()["calorie_goal"], 2000)
        self.assertIsNone(self.client.get("/api/profile/").json()["weight_kg"])
        response = self.client.put(
            f"/api/profile/?profile_id={family_id}",
            data=json.dumps({"weight_kg": 65, "height_cm": 170}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["weight_kg"], 65)
        self.assertIsNone(self.client.get("/api/profile/").json()["weight_kg"])
        response = self.client.post(
            f"/api/meals/?profile_id={family_id}",
            data=json.dumps(
                {
                    "food_id": self.food.id,
                    "quantity_grams": 100,
                    "date": "2026-11-09",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            f"/api/meals/?profile_id={family_id}",
            data=json.dumps(
                {
                    "food_id": family_food_id,
                    "quantity_grams": 100,
                    "date": "2026-11-09",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(self.client.get("/api/meals/?date=2026-11-09").json()), 0)
        self.assertEqual(
            len(self.client.get(f"/api/meals/?date=2026-11-09&profile_id={family_id}").json()),
            1,
        )

    def test_log_meal_calculates_nutrition_and_filters_by_date(self) -> None:
        response = self.client.post(
            "/api/meals/",
            data=json.dumps(
                {"food_id": self.food.id, "quantity_grams": 50, "date": "2026-11-09"}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["totals"]["calories"], 194.5)
        self.assertEqual(response.json()["totals"]["protein"], 8.45)
        self.assertEqual(response.json()["totals"]["fiber"], 5.3)
        self.assertAlmostEqual(response.json()["totals"]["sugar"], 0.495)
        self.assertEqual(response.json()["totals"]["sodium_mg"], 1)
        self.assertEqual(len(self.client.get("/api/meals/?date=2026-11-09").json()), 1)
        self.assertEqual(len(self.client.get("/api/meals/?date=2026-11-10").json()), 0)

    def test_log_multiple_meals_atomically(self) -> None:
        response = self.client.post(
            "/api/meals/",
            data=json.dumps(
                {
                    "date": "2026-11-09",
                    "items": [
                        {"food_id": self.food.id, "quantity_grams": 50},
                        {"food_id": 999999, "quantity_grams": 100},
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MealEntry.objects.filter(date="2026-11-09").exists())

        response = self.client.post(
            "/api/meals/",
            data=json.dumps(
                {
                    "date": "2026-11-09",
                    "items": [{"food_id": self.food.id, "quantity_grams": 50}],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.json()), 1)

    def test_list_meals_for_date_range(self) -> None:
        MealEntry.objects.create(
            profile=self.profile,
            food=self.food,
            quantity_grams=100,
            date="2026-11-09",
        )
        MealEntry.objects.create(
            profile=self.profile,
            food=self.food,
            quantity_grams=100,
            date="2026-11-11",
        )
        response = self.client.get(
            "/api/meals/?start_date=2026-11-09&end_date=2026-11-10"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

    def test_reject_incomplete_or_reversed_meal_date_range(self) -> None:
        for query in (
            "?start_date=2026-11-09",
            "?start_date=2026-11-11&end_date=2026-11-09",
            "?start_date=invalid&end_date=2026-11-09",
        ):
            with self.subTest(query=query):
                self.assertEqual(
                    self.client.get(f"/api/meals/{query}").status_code, 400
                )

    def test_update_goal_and_reject_invalid_values(self) -> None:
        payload = {
            "calorie_goal": 2200,
            "protein_goal": 160,
            "carbs_goal": 240,
            "fats_goal": 70,
        }
        response = self.client.put(
            "/api/goal/", data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), payload)

        payload["calorie_goal"] = -1
        response = self.client.put(
            "/api/goal/", data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_get_and_update_personal_measurements(self) -> None:
        response = self.client.get("/api/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "id": self.profile.id,
                "name": "Default",
                "weight_kg": None,
                "height_cm": None,
            },
        )

        payload = {"weight_kg": 72.5, "height_cm": 175.2}
        response = self.client.put(
            "/api/profile/", data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "id": self.profile.id,
                "name": "Default",
                **payload,
            },
        )
        self.assertEqual(
            self.client.get("/api/profile/").json()["weight_kg"],
            payload["weight_kg"],
        )

    def test_log_and_list_water_entries_by_profile_and_date(self) -> None:
        response = self.client.post(
            "/api/water/",
            data=json.dumps({"amount_ml": 350, "date": "2026-11-09"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        entry_id = response.json()["id"]
        self.assertEqual(response.json()["amount_ml"], 350)
        self.assertEqual(
            len(self.client.get("/api/water/?date=2026-11-09").json()), 1
        )
        self.assertEqual(
            len(self.client.get("/api/water/?date=2026-11-10").json()), 0
        )

        other_profile = UserProfile.objects.create(name="Water test profile")
        self.assertEqual(
            len(
                self.client.get(
                    f"/api/water/?date=2026-11-09&profile_id={other_profile.id}"
                ).json()
            ),
            0,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/water/{entry_id}/?profile_id={other_profile.id}"
            ).status_code,
            404,
        )

        response = self.client.post(
            "/api/water/",
            data=json.dumps({"amount_ml": 0, "date": "2026-11-09"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.delete(f"/api/water/{entry_id}/").status_code, 204)

    def test_log_workout_and_filter_by_date(self) -> None:
        payload = {
            "name": "Cycling",
            "duration_minutes": 45,
            "calories_burned": 300,
            "notes": "Easy pace",
            "date": "2026-11-09",
        }
        response = self.client.post(
            "/api/workouts/", data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["duration_minutes"], 45)
        self.assertEqual(response.json()["calories_burned"], 300)
        self.assertEqual(len(self.client.get("/api/workouts/?date=2026-11-09").json()), 1)
        self.assertEqual(len(self.client.get("/api/workouts/?date=2026-11-10").json()), 0)

        payload["duration_minutes"] = 0
        response = self.client.post(
            "/api/workouts/", data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

        workout = WorkoutEntry.objects.get(name="Cycling")
        self.assertEqual(
            self.client.delete(f"/api/workouts/{workout.id}/").status_code, 204
        )

    def test_record_body_measurements_and_filter_date_range(self) -> None:
        payload = {
            "weight_kg": 72.4,
            "waist_cm": 84.5,
            "body_fat_percentage": 20.2,
            "notes": "Morning measurement",
            "date": "2026-11-09",
        }
        response = self.client.post(
            "/api/body-measurements/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        measurement_id = response.json()["id"]
        self.assertEqual(response.json()["weight_kg"], 72.4)
        self.assertEqual(response.json()["waist_cm"], 84.5)
        self.assertEqual(
            len(
                self.client.get(
                    "/api/body-measurements/?start_date=2026-11-09&end_date=2026-11-10"
                ).json()
            ),
            1,
        )

        payload["body_fat_percentage"] = 101
        response = self.client.post(
            "/api/body-measurements/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.client.delete(
                f"/api/body-measurements/{measurement_id}/"
            ).status_code,
            204,
        )
        self.assertFalse(BodyMeasurement.objects.exists())

    def test_reject_invalid_personal_measurements(self) -> None:
        for payload in (
            {"weight_kg": 0, "height_cm": 175},
            {"weight_kg": 72, "height_cm": 301},
            {"weight_kg": "not-a-number", "height_cm": 175},
        ):
            with self.subTest(payload=payload):
                response = self.client.put(
                    "/api/profile/", data=json.dumps(payload), content_type="application/json"
                )
                self.assertEqual(response.status_code, 400)

    def test_delete_meal(self) -> None:
        meal = MealEntry.objects.create(
            profile=self.profile,
            food=self.food, quantity_grams=100, date="2026-11-09"
        )
        response = self.client.delete(f"/api/meals/{meal.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(MealEntry.objects.filter(pk=meal.id).exists())

    def test_delete_unused_food_and_reject_used_food(self) -> None:
        unused = Food.objects.create(
            profile=self.profile,
            name="Banana",
            calories_per_100g=89,
            protein_per_100g=1.1,
            carbs_per_100g=22.8,
            fats_per_100g=0.3,
        )
        response = self.client.delete(f"/api/foods/{unused.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Food.objects.filter(pk=unused.id).exists())

        MealEntry.objects.create(
            profile=self.profile,
            food=self.food,
            quantity_grams=100,
            date="2026-11-09",
        )
        response = self.client.delete(f"/api/foods/{self.food.id}/")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Food.objects.filter(pk=self.food.id).exists())

    def test_protein_recommendations_fit_remaining_goals_and_rank_density(self) -> None:
        foods = [
            {"id": 1, "name": "Chicken", "calories_per_100g": 165, "protein_per_100g": 31},
            {"id": 2, "name": "Tofu", "calories_per_100g": 144, "protein_per_100g": 17},
        ]
        recommendations = recommend_protein_foods(
            foods, calories_remaining=100, protein_remaining=20
        )
        self.assertEqual(recommendations[0]["food"]["name"], "Chicken")
        for recommendation in recommendations:
            self.assertLessEqual(recommendation["calories"], 100)
            self.assertLessEqual(recommendation["protein"], 20)
            self.assertLessEqual(recommendation["quantity_grams"], 100)

    def test_protein_recommendations_stop_when_a_goal_is_met(self) -> None:
        foods = [
            {"id": 1, "name": "Chicken", "calories_per_100g": 165, "protein_per_100g": 31}
        ]
        self.assertEqual(
            recommend_protein_foods(
                foods, calories_remaining=100, protein_remaining=0
            ),
            [],
        )

    def test_parse_meal_description_estimates_saved_food_portions(self) -> None:
        daal = {
            "name": "Daal",
            "calories_per_100g": 116,
            "protein_per_100g": 9,
            "carbs_per_100g": 20,
            "fats_per_100g": 0.4,
        }
        rice = {
            "name": "Rice",
            "calories_per_100g": 130,
            "protein_per_100g": 2.7,
            "carbs_per_100g": 28,
            "fats_per_100g": 0.3,
        }
        items = parse_meal_description("1 bowl daal, 2 cups rice", [daal, rice])
        self.assertEqual([item["quantity_grams"] for item in items], [240, 316])
        self.assertEqual(items[0]["totals"]["calories"], 278.4)
        self.assertEqual(items[1]["totals"]["protein"], 8.532)

    def test_parse_meal_description_rejects_unknown_foods(self) -> None:
        with self.assertRaisesRegex(ValueError, "Add it to the food library"):
            parse_meal_description("1 bowl daal", [])

    def test_weekly_calorie_goal_defaults_to_daily_goal_and_can_be_updated(self) -> None:
        response = self.client.get(
            "/api/weekly-calorie-goal/?week_start=2026-11-11"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["week_start"], "2026-11-09")
        self.assertEqual(response.json()["calorie_goal"], 14000)

        response = self.client.put(
            "/api/weekly-calorie-goal/",
            data=json.dumps(
                {"week_start": "2026-11-11", "calorie_goal": 12500}
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["week_start"], "2026-11-09")
        self.assertEqual(response.json()["calorie_goal"], 12500)

    def test_create_list_apply_and_delete_meal_template(self) -> None:
        apple = Food.objects.create(
            profile=self.profile,
            name="Apple",
            calories_per_100g=52,
            protein_per_100g=0.3,
            carbs_per_100g=13.8,
            fats_per_100g=0.2,
        )
        response = self.client.post(
            "/api/meal-templates/",
            data=json.dumps(
                {
                    "name": "Breakfast",
                    "items": [
                        {"food_id": self.food.id, "quantity_grams": 50},
                        {"food_id": apple.id, "quantity_grams": 200},
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        template = response.json()
        self.assertEqual(template["name"], "Breakfast")
        self.assertEqual(len(template["items"]), 2)
        self.assertEqual(template["totals"]["calories"], 298.5)

        response = self.client.get("/api/meal-templates/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

        response = self.client.delete(f"/api/meal-templates/{template['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(MealTemplate.objects.filter(pk=template["id"]).exists())

    def test_template_creation_rolls_back_when_an_item_is_invalid(self) -> None:
        response = self.client.post(
            "/api/meal-templates/",
            data=json.dumps(
                {
                    "name": "Broken template",
                    "items": [
                        {"food_id": self.food.id, "quantity_grams": 50},
                        {"food_id": 999999, "quantity_grams": 100},
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(MealTemplate.objects.filter(name="Broken template").exists())

    def test_food_used_by_template_cannot_be_deleted(self) -> None:
        template = MealTemplate.objects.create(
            profile=self.profile,
            name="Oats template",
        )
        MealTemplateItem.objects.create(
            template=template,
            food=self.food,
            quantity_grams=50,
        )
        response = self.client.delete(f"/api/foods/{self.food.id}/")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Food.objects.filter(pk=self.food.id).exists())

    def test_create_list_log_and_delete_recipe(self) -> None:
        apple = Food.objects.create(
            profile=self.profile,
            name="Apple",
            calories_per_100g=52,
            protein_per_100g=0.3,
            carbs_per_100g=13.8,
            fats_per_100g=0.2,
        )
        response = self.client.post(
            "/api/recipes/",
            data=json.dumps(
                {
                    "name": "Oat bowl",
                    "instructions": "Mix and serve.",
                    "servings": 2,
                    "ingredients": [
                        {"food_id": self.food.id, "quantity_grams": 50},
                        {"food_id": apple.id, "quantity_grams": 200},
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        recipe = response.json()
        self.assertEqual(recipe["name"], "Oat bowl")
        self.assertEqual(len(recipe["ingredients"]), 2)
        self.assertEqual(recipe["totals"]["calories"], 298.5)
        self.assertEqual(recipe["per_serving"]["calories"], 149.25)

        self.assertEqual(len(self.client.get("/api/recipes/").json()), 1)
        response = self.client.post(
            f"/api/recipes/{recipe['id']}/log/",
            data=json.dumps({"date": "2026-11-09", "servings": 0.5}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.json()), 2)
        self.assertEqual(
            sum(meal["totals"]["calories"] for meal in response.json()),
            149.25,
        )
        self.assertEqual(len(self.client.get("/api/meals/?date=2026-11-09").json()), 2)

        response = self.client.delete(f"/api/recipes/{recipe['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Recipe.objects.filter(pk=recipe["id"]).exists())
        self.assertFalse(RecipeIngredient.objects.filter(recipe_id=recipe["id"]).exists())

    def test_recipe_creation_rolls_back_invalid_ingredients(self) -> None:
        response = self.client.post(
            "/api/recipes/",
            data=json.dumps(
                {
                    "name": "Invalid recipe",
                    "ingredients": [
                        {"food_id": self.food.id, "quantity_grams": 50},
                        {"food_id": 999999, "quantity_grams": 100},
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Recipe.objects.filter(name="Invalid recipe").exists())

    def test_recipe_is_scoped_to_active_profile(self) -> None:
        recipe = Recipe.objects.create(
            profile=self.profile,
            name="Oats recipe",
            servings=1,
        )
        RecipeIngredient.objects.create(
            recipe=recipe,
            food=self.food,
            quantity_grams=50,
        )
        response = self.client.post(
            "/api/profiles/",
            data=json.dumps({"name": "Another profile"}),
            content_type="application/json",
        )
        other_profile_id = response.json()["id"]
        self.assertEqual(
            self.client.get(f"/api/recipes/?profile_id={other_profile_id}").json(),
            [],
        )
        self.assertEqual(
            self.client.delete(f"/api/recipes/{recipe.id}/?profile_id={other_profile_id}").status_code,
            404,
        )
