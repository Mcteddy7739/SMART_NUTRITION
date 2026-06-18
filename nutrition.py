import json
import os
from datetime import datetime
from firebase_admin import db

# Point directly to your local JSON database
FOOD_DB_PATH = "food_db.json"


def load_db():
    if os.path.exists(FOOD_DB_PATH):
        with open(FOOD_DB_PATH, 'r') as file:
            return json.load(file)
    print("⚠️ Warning: food_db.json not found!")
    return {}


def save_db(data):
    with open(FOOD_DB_PATH, 'w') as file:
        json.dump(data, file, indent=4)


def calculate_macros(food_name, grams, food_db):
    if food_name not in food_db:
        return None
    info = food_db[food_name]
    ratio = grams / 100.0
    return {
        "calories": round(info["calories_per_100g"] * ratio),
        "protein": round(info["protein_per_100g"] * ratio, 1),
        "carbs": round(info["carbs_per_100g"] * ratio, 1),
        "fat": round(info["fat_per_100g"] * ratio, 1)
    }


def log_to_firebase(username, food_name, weight, macros):
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.reference(f'users/{username}/history/{timestamp}').set({
            'type': 'food', 'food': food_name, 'weight_g': weight,
            'calories': macros['calories'], 'protein_g': macros['protein'],
            'carbs_g': macros['carbs'], 'fat_g': macros['fat']
        })
    except Exception as e:
        print(f"⚠️ Cloud sync error: {e}")


def log_workout(username, exercise, burned):
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.reference(f'users/{username}/history/{timestamp}').set({
            'type': 'workout', 'exercise': exercise, 'calories': burned
        })
    except Exception as e:
        print(f"⚠️ Cloud sync error: {e}")


def log_water(username, ml_amount):
    try:
        today_str = datetime.now().strftime("%Y-%m-%d")
        ref = db.reference(f'users/{username}/water/{today_str}')
        current = ref.get() or 0
        ref.set(current + ml_amount)
    except Exception as e:
        print(f"⚠️ Cloud sync error: {e}")


def get_todays_stats(username):
    try:
        today_str = datetime.now().strftime("%Y-%m-%d")
        history = db.reference(f'users/{username}/history').get() or {}
        water = db.reference(f'users/{username}/water/{today_str}').get() or 0

        eaten_cal, burned_cal = 0, 0
        pro, carb, fat = 0, 0, 0

        for ts, item in history.items():
            if ts.startswith(today_str):
                if item.get('type', 'food') == 'food':
                    eaten_cal += item.get('calories', 0)
                    pro += item.get('protein_g', 0)
                    carb += item.get('carbs_g', 0)
                    fat += item.get('fat_g', 0)
                elif item.get('type') == 'workout':
                    burned_cal += item.get('calories',
                                           item.get('calories_burned', 0))

        return {"eaten": eaten_cal, "burned": burned_cal, "net": eaten_cal - burned_cal,
                "protein": pro, "carbs": carb, "fat": fat, "water": water}
    except Exception as e:
        return {"eaten": 0, "burned": 0, "net": 0, "protein": 0, "carbs": 0, "fat": 0, "water": 0}


def get_historical_progress(username):
    try:
        history = db.reference(f'users/{username}/history').get() or {}
        daily_totals = {}

        for ts, item in history.items():
            date = ts.split(" ")[0]
            if date not in daily_totals:
                daily_totals[date] = {"eaten": 0, "burned": 0}

            if item.get('type', 'food') == 'food':
                daily_totals[date]["eaten"] += item.get('calories', 0)
            elif item.get('type') == 'workout':
                daily_totals[date]["burned"] += item.get(
                    'calories', item.get('calories_burned', 0))

        return daily_totals
    except Exception as e:
        return {}


def get_todays_logs(username):
    try:
        today_str = datetime.now().strftime("%Y-%m-%d")
        history = db.reference(f'users/{username}/history').get() or {}

        result = []
        for timestamp, item in history.items():
            if timestamp.startswith(today_str) and item.get('type', 'food') == 'food':
                item['id'] = timestamp
                result.append(item)

        result.sort(key=lambda x: x['id'], reverse=True)
        return result
    except Exception as e:
        print(f"❌ Error fetching food logs: {e}")
        return []


def get_todays_workouts(username):
    try:
        today_str = datetime.now().strftime("%Y-%m-%d")
        history = db.reference(f'users/{username}/history').get() or {}

        result = []
        for timestamp, item in history.items():
            if timestamp.startswith(today_str) and item.get('type') == 'workout':
                item['id'] = timestamp
                if 'calories_burned' in item:
                    item['calories'] = item['calories_burned']
                result.append(item)

        result.sort(key=lambda x: x['id'], reverse=True)
        return result
    except Exception as e:
        print(f"❌ Error fetching workout logs: {e}")
        return []


def delete_food_log(username, log_id):
    try:
        db.reference(f'users/{username}/history/{log_id}').delete()
        print(f"✅ Successfully deleted food log: {log_id}")
        return True
    except Exception as e:
        print(f"❌ Error deleting food log: {e}")
        return False


def delete_workout_log(username, log_id):
    try:
        db.reference(f'users/{username}/history/{log_id}').delete()
        print(f"✅ Successfully deleted workout log: {log_id}")
        return True
    except Exception as e:
        print(f"❌ Error deleting workout log: {e}")
        return False
