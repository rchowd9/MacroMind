from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class UserProfile(models.Model):
    name = models.CharField(max_length=120, unique=True)
    weight_kg = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    height_cm = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Food(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="foods")
    name = models.CharField(max_length=120)
    serving_label = models.CharField(max_length=50, blank=True, default="")
    serving_size_grams = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0.01)],
    )
    calories_per_100g = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0)])
    protein_per_100g = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0)])
    carbs_per_100g = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0)])
    fats_per_100g = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0)])
    fiber_per_100g = models.DecimalField(max_digits=6, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    sugar_per_100g = models.DecimalField(max_digits=6, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    sodium_mg_per_100g = models.DecimalField(max_digits=7, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["profile", "name"], name="api_food_profile_name_uniq"),
        ]

    def __str__(self) -> str:
        return self.name


class Goal(models.Model):
    profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name="goal")
    calorie_goal = models.PositiveIntegerField(default=2000)
    protein_goal = models.PositiveIntegerField(default=150)
    carbs_goal = models.PositiveIntegerField(default=250)
    fats_goal = models.PositiveIntegerField(default=65)

    class Meta:
        verbose_name = "daily goal"


class MealEntry(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="meal_entries")
    food = models.ForeignKey(Food, on_delete=models.PROTECT, related_name="meal_entries")
    quantity_grams = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0.01)])
    date = models.DateField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["date", "created_at"], name="api_meal_day_created_idx"),
        ]


class WeeklyCalorieGoal(models.Model):
    profile = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="weekly_calorie_goals",
    )
    week_start = models.DateField()
    calorie_goal = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["week_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "week_start"],
                name="api_weekly_goal_profile_week_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.week_start.isoformat()}: {self.calorie_goal} kcal"


class MealTemplate(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="meal_templates")
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "name"],
                name="api_meal_template_profile_name_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class MealTemplateItem(models.Model):
    template = models.ForeignKey(MealTemplate, on_delete=models.CASCADE, related_name="items")
    food = models.ForeignKey(Food, on_delete=models.PROTECT, related_name="template_items")
    quantity_grams = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )

    class Meta:
        ordering = ["id"]


class Recipe(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="recipes")
    name = models.CharField(max_length=120)
    instructions = models.TextField(blank=True)
    servings = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "name"],
                name="api_recipe_profile_name_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="ingredients")
    food = models.ForeignKey(Food, on_delete=models.PROTECT, related_name="recipe_ingredients")
    quantity_grams = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )

    class Meta:
        ordering = ["id"]


class WaterEntry(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="water_entries")
    amount_ml = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    date = models.DateField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class WorkoutEntry(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="workouts")
    name = models.CharField(max_length=120)
    duration_minutes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    calories_burned = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    date = models.DateField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "created_at", "id"]


class BodyMeasurement(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="measurements")
    weight_kg = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    waist_cm = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0.01)],
    )
    body_fat_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    date = models.DateField(db_index=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]
