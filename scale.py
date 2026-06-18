# scale.py
import time

try:
    import RPi.GPIO as GPIO
    from hx711 import HX711
    ON_PI = True
except ImportError:
    ON_PI = False
    print("⚠️ Not on Raspberry Pi. Scale running in SIMULATION mode.")

# ⚠️ YOUR CALIBRATED RATIO:
RATIO = -439.99374999999964

# We will dynamically calculate the offset on startup to fix the "not showing 0" issue.
DYNAMIC_OFFSET = 0.0

if ON_PI:
    hx = HX711(dout_pin=5, pd_sck_pin=6)
    print("⚖️ Initializing scale... PLEASE ENSURE SCALE IS EMPTY!")
    
    # --- NEW AUTO-TARE (ZEROING) SEQUENCE ---
    try:
        total = 0
        for _ in range(20): # Read 20 times to get a solid, stable baseline
            res = hx.get_raw_data()
            val = res[0] if type(res) is list else res
            total += val
            time.sleep(0.05)
            
        DYNAMIC_OFFSET = total / 20
        print(f"✅ Scale zeroed! New dynamic offset: {DYNAMIC_OFFSET}")
        
    except Exception as e:
        print(f"⚠️ Tare Error: {e}")
        # Fallback to your old hardcoded offset just in case the sensor glitches on boot
        DYNAMIC_OFFSET = -180001.2 
        
    print("⚖️ Calibrated Hardware Scale ready!")

def get_food_weight():
    """Reads the current weight using your custom calibration math."""
    if not ON_PI:
        return 100.0 # Fake 100g for testing on a Mac
        
    try:
        # Take 10 readings to get an accurate average
        total = 0
        for _ in range(10):
            res = hx.get_raw_data()
            val = res[0] if type(res) is list else res
            total += val
            time.sleep(0.05)
            
        avg_raw = total / 10
        
        # Use the dynamically calculated offset so it ALWAYS starts perfectly at 0
        weight_in_grams = (avg_raw - DYNAMIC_OFFSET) / RATIO
        
        final_weight = round(weight_in_grams, 1)
        
        # --- THE DEADZONE FILTER ---
        # If the scale jitters slightly due to wind or table vibrations, force it to 0.0
        if -1.0 < final_weight < 1.0: 
            final_weight = 0.0
            
        return abs(final_weight)

    except Exception as e:
        print(f"⚠️ Scale Error: {e}")
        return 0.0