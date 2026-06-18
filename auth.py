import firebase_admin
from firebase_admin import credentials, db
import hashlib
import os


def init_firebase():
    try:
        if not firebase_admin._apps:
            # Safely look for your specific key file
            if os.path.exists('serviceAccountKey.json'):
                # Your exact live Firebase URL
                db_url = "https://nutrition-df0a0-default-rtdb.asia-southeast1.firebasedatabase.app/"

                cred = credentials.Certificate('serviceAccountKey.json')
                firebase_admin.initialize_app(cred, {'databaseURL': db_url})
                print("☁️ Firebase Connected to Cloud!")

            else:
                print("⚠️ No Firebase Key found. Running in Offline/Local Mode.")
                return False

        return True
    except Exception as e:
        print(f"⚠️ Firebase Initialization Error: {e}")
        return False


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def calculate_health_targets(height_cm, weight_kg, active_level, target_weight, months):
    # 1. Calculate BMI
    height_m = height_cm / 100.0
    bmi = round(weight_kg / (height_m ** 2), 1)

    # 2. Activity Multiplier
    multipliers = {1: 1.2, 2: 1.375, 3: 1.55, 4: 1.725}
    activity_mult = multipliers.get(active_level, 1.2)

    # 3. Calculate Maintenance Calories (TDEE)
    tdee = weight_kg * 24 * activity_mult

    # 4. Calculate Goal Adjustment
    if months > 0:
        weight_diff = target_weight - weight_kg
        total_cal_diff = weight_diff * 7700
        daily_cal_adj = total_cal_diff / (months * 30)
        target_calories = int(tdee + daily_cal_adj)
    else:
        target_calories = int(tdee)

    if target_calories < 1200:
        target_calories = 1200

    # 5. Hydration (35ml per kg of body weight)
    target_hydration = int(weight_kg * 35)

    return bmi, target_calories, target_hydration


def register(username, password, gender):
    ref = db.reference(f'users/{username}')
    if ref.get() is not None:
        return False

    bmi, target_cal, target_hyd = calculate_health_targets(
        height_cm=170, weight_kg=70, active_level=2, target_weight=70, months=3)

    ref.set({
        'password': hash_password(password),
        'profile': {
            'gender': gender,
            'height_cm': 170,
            'weight_kg': 70,
            'active_level': 2,
            'target_weight_kg': 70,
            'months_to_goal': 3,
            'bmi': bmi,
            'target_calories': target_cal,
            'target_hydration_ml': target_hyd
        }
    })
    return True


def update_profile(username, height_cm, weight_kg, active_level, target_weight, months):
    ref = db.reference(f'users/{username}/profile')
    bmi, target_cal, target_hyd = calculate_health_targets(
        height_cm, weight_kg, active_level, target_weight, months)

    ref.update({
        'height_cm': height_cm, 'weight_kg': weight_kg,
        'active_level': active_level, 'target_weight_kg': target_weight,
        'months_to_goal': months, 'bmi': bmi,
        'target_calories': target_cal, 'target_hydration_ml': target_hyd
    })
    return True


def login(username, password):
    ref = db.reference(f'users/{username}')
    user_data = ref.get()
    if user_data and user_data.get('password') == hash_password(password):
        return True
    return False


def get_user_profile(username):
    ref = db.reference(f'users/{username}/profile')
    return ref.get()


def is_admin(username):
    ref = db.reference(f'users/{username}')
    user_data = ref.get()
    if user_data and user_data.get('role') == 'admin':
        return True
    return False
