# MacroMind

MacroMind is a multi-profile calorie and macronutrient tracker. The Streamlit app is the user interface; Django provides a JSON API and stores profiles, foods, recipes, goals, and meal entries in SQLite or PostgreSQL. Profiles are selectable within one shared app and do not require individual sign-in.

Nutrition values are stored per 100 g and scaled by the logged serving size. The starter food library is for demonstration; verify values against the food labels you use.

## Run locally

Requires Python 3.10 or newer.

1. Create and activate a virtual environment, then install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Set the same API token in each terminal (choose your own long random value):

   ```powershell
   $env:MACROMIND_API_TOKEN = "replace-with-a-long-random-token"
   ```

3. In the first terminal, initialize and start Django:

   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

4. In a second terminal, set the same token and start Streamlit:

   ```powershell
   $env:MACROMIND_API_TOKEN = "replace-with-a-long-random-token"
   streamlit run app.py
   ```

The app is available at `http://localhost:8501`. For a different backend address, set `MACROMIND_API_URL`.

## Features

- Add foods with calories, protein, carbohydrates, fat, fiber, sugar, and sodium per 100 g.
- Browse profile-specific foods as cards showing calories, macros, and other nutrients; custom foods are saved to the active profile.
- Create named profiles so family or team members can track independently. Foods, recipes, logs, goals, measurements, and weekly budgets are separated by profile.
- Log a gram-based portion for a selected day and remove entries.
- Describe meals in natural language to estimate saved-food portions and macros before logging.
- Save recipes with ingredients, quantities, instructions, and serving counts; review total and per-serving nutrition and log a selected number of servings.
- Set daily calorie and macro goals; view intake, remaining calories, goal progress, and an alert when the daily calorie limit is exceeded.
- Save personal weight (kg) and height (cm) in the sidebar.
- Get portion-sized, high-protein food picks that fit remaining calorie and protein goals.
- Review a seven-day calorie trend with average intake, goal-range days, and daily macros.
- Compare daily calories with the goal and view estimated calorie contributions from protein, carbohydrates, and fat.
- Remove foods that have never been used in a meal log.
- Download the seven-day nutrition trend as a CSV report.
- Set a calorie budget for any seven-day period and track it in weekly insights.
- Build reusable meal templates from saved foods and apply them to a tracking date.
- Log water intake and workouts, including duration and optional calorie estimates.
- Save dated weight, waist, and body-fat measurements and view a 30-day weight trend.
- Store profile-scoped nutrition and wellness records in Django's SQLite or PostgreSQL database.

## API

All API routes except the health check require `Authorization: Bearer <MACROMIND_API_TOKEN>`. Profile-scoped routes accept an optional `profile_id` query parameter; requests without one use the default profile for compatibility. A shared API token grants access to all profiles, so profile selection is not an authentication or access-control boundary.

Meal descriptions are parsed locally against foods in the food library. Serving conversions (for example, cups and bowls) are estimates; verify the preview and food nutrition values before logging.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health/` | Backend health check |
| GET, POST | `/api/foods/` | List or add foods |
| GET, POST | `/api/profiles/` | List or create profiles |
| GET, PUT | `/api/goal/` | Read or update the daily goal |
| GET, PUT | `/api/profile/` | Read or update personal weight (kg) and height (cm) |
| GET, POST | `/api/meals/` | List meals (`?date=YYYY-MM-DD` or `?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`) or log a meal |
| DELETE | `/api/foods/<id>/` | Remove an unused food |
| DELETE | `/api/meals/<id>/` | Remove a meal entry |
| GET, PUT | `/api/weekly-calorie-goal/?week_start=YYYY-MM-DD` | Read or update a seven-day calorie budget |
| GET, POST | `/api/meal-templates/` | List or create reusable meal templates |
| DELETE | `/api/meal-templates/<id>/` | Remove a meal template |
| GET, POST | `/api/recipes/` | List or create recipes and ingredient lists |
| POST | `/api/recipes/<id>/log/` | Log a recipe serving count for a date |
| DELETE | `/api/recipes/<id>/` | Remove a recipe |
| GET, POST | `/api/water/` | List daily water entries or log an amount in mL |
| DELETE | `/api/water/<id>/` | Remove a water entry |
| GET, POST | `/api/workouts/` | List workouts for a date or log a workout |
| DELETE | `/api/workouts/<id>/` | Remove a workout |
| GET, POST | `/api/body-measurements/` | List measurements for a date range or record weight, waist, and body-fat data |
| DELETE | `/api/body-measurements/<id>/` | Remove a body measurement |

Water, workout, and body-measurement list routes accept `?date=YYYY-MM-DD`; the workout and measurement routes also accept `?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`. All tracking records are isolated by the active profile.

## Deployment

Deploy Django and Streamlit as separate services. Configure `MACROMIND_API_TOKEN` on both services with the same secret. Everyone using that token can access every profile; use a separate authenticated identity and authorization layer if profiles require private access. On Streamlit, values may be set in the app's secrets, for example:

```toml
MACROMIND_API_URL = "https://your-backend.example.com"
MACROMIND_API_TOKEN = "your-long-random-token"
```

For Django, configure `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS`, `MACROMIND_API_TOKEN`, and either a PostgreSQL `DATABASE_URL` or a SQLite `MACROMIND_DATABASE` path. PostgreSQL is recommended for a shared deployment:

```powershell
$env:DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/macromind"
$env:DATABASE_SSL_REQUIRE = "true"
$env:DATABASE_CONN_MAX_AGE = "600"
```

Run `python manage.py migrate` as a release/startup step, then serve `config.wsgi:application` with a production WSGI server (for example `gunicorn config.wsgi:application`). Streamlit should use `streamlit run app.py`. Put the backend behind HTTPS and use a persistent database appropriate for the expected concurrency.
