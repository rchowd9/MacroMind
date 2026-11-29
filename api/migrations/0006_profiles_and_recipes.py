import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def assign_existing_data_to_default_profile(apps, _schema_editor):
    UserProfile = apps.get_model("api", "UserProfile")
    Food = apps.get_model("api", "Food")
    Goal = apps.get_model("api", "Goal")
    MealEntry = apps.get_model("api", "MealEntry")
    WeeklyCalorieGoal = apps.get_model("api", "WeeklyCalorieGoal")
    MealTemplate = apps.get_model("api", "MealTemplate")

    profile, _ = UserProfile.objects.get_or_create(
        pk=1,
        defaults={"name": "Default"},
    )
    for model in (Food, Goal, MealEntry, WeeklyCalorieGoal, MealTemplate):
        model.objects.filter(profile__isnull=True).update(profile_id=profile.pk)
    Goal.objects.get_or_create(
        profile_id=profile.pk,
        defaults={
            "calorie_goal": 2000,
            "protein_goal": 150,
            "carbs_goal": 250,
            "fats_goal": 65,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0005_mealentry_api_meal_day_created_idx"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="userprofile",
            options={"ordering": ["name"]},
        ),
        migrations.AddField(
            model_name="userprofile",
            name="name",
            field=models.CharField(default="Default", max_length=120, unique=True),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="food",
            name="profile",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="foods",
                to="api.userprofile",
            ),
        ),
        migrations.AddField(
            model_name="goal",
            name="profile",
            field=models.OneToOneField(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="goal",
                to="api.userprofile",
            ),
        ),
        migrations.AddField(
            model_name="mealentry",
            name="profile",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="meal_entries",
                to="api.userprofile",
            ),
        ),
        migrations.AddField(
            model_name="weeklycaloriegoal",
            name="profile",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="weekly_calorie_goals",
                to="api.userprofile",
            ),
        ),
        migrations.AddField(
            model_name="mealtemplate",
            name="profile",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="meal_templates",
                to="api.userprofile",
            ),
        ),
        migrations.RunPython(
            assign_existing_data_to_default_profile,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="food",
            name="profile",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="foods",
                to="api.userprofile",
            ),
        ),
        migrations.AlterField(
            model_name="goal",
            name="profile",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="goal",
                to="api.userprofile",
            ),
        ),
        migrations.AlterField(
            model_name="mealentry",
            name="profile",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="meal_entries",
                to="api.userprofile",
            ),
        ),
        migrations.AlterField(
            model_name="weeklycaloriegoal",
            name="profile",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="weekly_calorie_goals",
                to="api.userprofile",
            ),
        ),
        migrations.AlterField(
            model_name="mealtemplate",
            name="profile",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="meal_templates",
                to="api.userprofile",
            ),
        ),
        migrations.AlterField(
            model_name="food",
            name="name",
            field=models.CharField(max_length=120),
        ),
        migrations.AlterField(
            model_name="weeklycaloriegoal",
            name="week_start",
            field=models.DateField(),
        ),
        migrations.AlterField(
            model_name="mealtemplate",
            name="name",
            field=models.CharField(max_length=120),
        ),
        migrations.AddConstraint(
            model_name="food",
            constraint=models.UniqueConstraint(
                fields=("profile", "name"),
                name="api_food_profile_name_uniq",
            ),
        ),
        migrations.AddConstraint(
            model_name="weeklycaloriegoal",
            constraint=models.UniqueConstraint(
                fields=("profile", "week_start"),
                name="api_weekly_goal_profile_week_uniq",
            ),
        ),
        migrations.AddConstraint(
            model_name="mealtemplate",
            constraint=models.UniqueConstraint(
                fields=("profile", "name"),
                name="api_meal_template_profile_name_uniq",
            ),
        ),
        migrations.CreateModel(
            name="Recipe",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=120)),
                ("instructions", models.TextField(blank=True)),
                ("servings", models.PositiveSmallIntegerField(default=1)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "profile",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="recipes",
                        to="api.userprofile",
                    ),
                ),
            ],
            options={
                "ordering": ["name"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("profile", "name"),
                        name="api_recipe_profile_name_uniq",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RecipeIngredient",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "quantity_grams",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=8,
                        validators=[django.core.validators.MinValueValidator(0.01)],
                    ),
                ),
                (
                    "food",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="recipe_ingredients",
                        to="api.food",
                    ),
                ),
                (
                    "recipe",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ingredients",
                        to="api.recipe",
                    ),
                ),
            ],
            options={"ordering": ["id"]},
        ),
    ]
