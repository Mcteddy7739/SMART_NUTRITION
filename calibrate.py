# calibrate.py
import time
import RPi.GPIO as GPIO
from hx711 import HX711

def get_average(hx, readings=20):
    total = 0
    successful = 0
    for _ in range(readings):
        try:
            # Safely grab the raw data regardless of library formatting
            res = hx.get_raw_data()
            val = res[0] if type(res) is list else res
            total += val
            successful += 1
        except:
            pass
        time.sleep(0.1) # Wait a tiny bit between reads
    return total / successful if successful > 0 else 0

try:
    print("⚖️ Starting Scale Calibration...")
    hx = HX711(dout_pin=5, pd_sck_pin=6)
    
    print("1. Remove all weight from the scale.")
    time.sleep(2)
    print("   Reading zero/empty weight... please wait 2 seconds.")
    zero_offset = get_average(hx, 20)
    print(f"   Scale zeroed! (Offset: {zero_offset})")

    print("\n2. Place an item with a KNOWN weight (e.g., your phone) on the scale.")
    known_weight = float(input("   Enter the known weight in grams: "))

    print("3. Calculating... please wait 2 seconds.")
    known_val = get_average(hx, 20)
    
    # The Math!
    ratio = (known_val - zero_offset) / known_weight

    print(f"\n✅ CALIBRATION COMPLETE!")
    print(f"YOUR OFFSET IS: {zero_offset}")
    print(f"YOUR RATIO IS: {ratio}")
    print("⚠️ You will need BOTH of these numbers for your scale.py!")

except Exception as e:
    print(f"⚠️ Calibration Error: {e}")
finally:
    GPIO.cleanup()