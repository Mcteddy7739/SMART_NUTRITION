# gui_main.py
import tkinter as tk
import customtkinter as ctk
from tkinter import messagebox, filedialog
import cv2
import os
import time
import calendar
import threading
from datetime import datetime
from ultralytics import YOLO
from PIL import Image, ImageTk
import auth
import nutrition
import scale  

# ==========================================
# 1. INITIALIZATION & SETUP
# ==========================================
auth.init_firebase()
food_db = nutrition.load_db()

print("🧠 Loading YOLO AI Model...")
model = YOLO("best_food_model.pt")

current_user = None
is_current_admin = False

# Software Memory
current_plate_weight = 0.0 
has_seen_meme_today = False 

# Calendar Time-Travel Variables
current_view_month = datetime.now().month
current_view_year = datetime.now().year

# Dashboard Animation Memory
last_known_cal = 0
last_known_water = 0
last_known_pro = 0
last_known_fat = 0
last_known_carb = 0

# Goal Wizard Memory
wizard_slides = []
current_slide_idx = 0
wizard_data = {
    'age': 20, 
    'height': 170.0, 
    'weight': 70.0, 
    'activity_mult': 1.2, 
    'activity_level': 1,
    'goal': 'Maintain', 
    'target_weight': 70.0, 
    'months': 6.0
}

# Scientific Calorie Burn Rates
EXERCISE_RATES = {
    "Running (Fast)": 11.5, "Running (Jogging)": 8.0,
    "Walking (Brisk)": 5.0, "Cycling (Moderate)": 7.5,
    "Swimming": 8.5, "Weightlifting": 5.0,
    "Yoga / Stretching": 3.0, "HIIT / Crossfit": 10.0,
    "Jump Rope": 12.0
}

# STRICT Premium Dark Mode Settings
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("green")

# Modern Color Palette
BG_COLOR = "#0F172A"       
CARD_COLOR = "#1E293B"     
INPUT_BG = "#0B1120"       
ACCENT_GREEN = "#10B981"   
ACCENT_BLUE = "#3B82F6"    
ACCENT_RED = "#EF4444"     
TEXT_MAIN = "#F8FAFC"      
TEXT_MUTED = "#94A3B8"     
BORDER_COLOR = "#334155"   

# ==========================================
# 2. CORE LOGIC FUNCTIONS
# ==========================================
def finalize_logging(food_name, grams):
    if grams <= 0: grams = 100.0 
    macros = nutrition.calculate_macros(food_name, grams, food_db)
    nutrition.log_to_firebase(current_user, food_name, grams, macros)
    messagebox.showinfo("Logged!", f"✅ Logged {round(grams, 1)}g of {food_name}\n🔥 +{macros['calories']} kcal")
    populate_home() 
    check_daily_mission()

def delete_log_ui(log_id, is_workout=False):
    if not log_id:
        messagebox.showerror("Database Error", "Log ID missing!")
        return
    item_type = "workout" if is_workout else "food"
    if messagebox.askyesno("Delete Entry", f"Are you sure you want to remove this {item_type} from today's log?"):
        if is_workout:
            try: success = nutrition.delete_workout_log(current_user, log_id)
            except: success = False
        else:
            success = nutrition.delete_food_log(current_user, log_id)
            
        if success: populate_home() 
        else: messagebox.showerror("Error", "Could not delete log.")

def check_daily_mission():
    global has_seen_meme_today
    if has_seen_meme_today or not current_user: return 

    profile = auth.get_user_profile(current_user) or {}
    target = profile.get('target_calories', 2000)
    stats = nutrition.get_todays_stats(current_user)
    net_cal = stats['net']
    weight = float(profile.get('weight_kg', 70))
    target_weight = float(profile.get('target_weight_kg', 70))
    
    if target_weight < weight: user_goal = "lose"
    elif target_weight > weight: user_goal = "gain"
    else: user_goal = "maintain"

    success = False
    failed = False

    if user_goal == "lose":
        if (target - 400) <= net_cal <= target: success = True
        elif net_cal > target: failed = True
    elif user_goal == "gain":
        if net_cal >= target: success = True
    else: 
        if abs(net_cal - target) <= 200: success = True
        elif net_cal > (target + 200): failed = True

    if success or failed:
        has_seen_meme_today = True 
        today_str = datetime.now().strftime("%Y-%m-%d")
        trigger_meme_animation(today_str, net_cal, target, user_goal, force_fail=failed)

def animate_dashboard_metric(progress_bar, text_label, start_val, end_val, max_val, text_format):
    if max_val <= 0: max_val = 1 
    def set_bar(val):
        progress_bar.set(min(max(val, 0) / max_val, 1.0))
        
    steps = 15
    diff = end_val - start_val
    if diff == 0:
        set_bar(end_val)
        text_label.configure(text=text_format.format(int(end_val)))
        return
        
    step_amt = diff / steps
    for i in range(1, steps + 1):
        current = start_val + (step_amt * i)
        set_bar(current)
        text_label.configure(text=text_format.format(int(current)))
        progress_bar.update()
        time.sleep(0.015) 
        
    set_bar(end_val)
    text_label.configure(text=text_format.format(int(end_val)))

def show_screen(screen_name):
    frame_home.pack_forget()
    frame_goals.pack_forget()
    frame_workout.pack_forget()
    frame_progress.pack_forget()
    
    btn_home.configure(fg_color="transparent")
    btn_goals.configure(fg_color="transparent")
    btn_workout.configure(fg_color="transparent")
    btn_progress.configure(fg_color="transparent")
    
    if screen_name == "home":
        frame_home.pack(fill="both", expand=True, padx=30, pady=30)
        btn_home.configure(fg_color="#334155") 
        populate_home()
    elif screen_name == "goals":
        frame_goals.pack(fill="both", expand=True, padx=30, pady=30)
        btn_goals.configure(fg_color="#334155")
        populate_goals() 
    elif screen_name == "workout":
        frame_workout.pack(fill="both", expand=True, padx=30, pady=30)
        btn_workout.configure(fg_color="#334155")
    elif screen_name == "progress":
        frame_progress.pack(fill="both", expand=True, padx=30, pady=30)
        btn_progress.configure(fg_color="#334155")
        populate_progress(reset_to_current=True) 

def populate_home():
    global last_known_cal, last_known_water, last_known_pro, last_known_fat, last_known_carb
    profile = auth.get_user_profile(current_user) or {}
    stats = nutrition.get_todays_stats(current_user)
    
    target_cal = profile.get('target_calories', 2000)
    target_hyd = profile.get('target_hydration_ml', 2000)
    
    net_cal = stats['net']
    water = stats['water']
    pro = stats['protein']
    fat = stats['fat']
    carb = stats['carbs']

    for widget in scroll_logs.winfo_children(): widget.destroy()
        
    try:
        food_logs = nutrition.get_todays_logs(current_user) or []
        workout_logs = nutrition.get_todays_workouts(current_user) or []
        all_logs = food_logs + workout_logs
        
        if not all_logs:
            ctk.CTkLabel(scroll_logs, text="No activity logged yet today.", text_color=TEXT_MUTED, font=("Inter", 14)).pack(pady=30)
            
        for item in all_logs:
            is_workout = 'exercise' in item
            row = ctk.CTkFrame(scroll_logs, fg_color="#334155", corner_radius=10)
            row.pack(fill="x", pady=4, padx=5)
            
            if is_workout:
                name = item.get('exercise', 'Workout').title()
                cal = item.get('calories', 0)
                ctk.CTkLabel(row, text=f"💪 {name}", font=("Inter", 14, "bold"), text_color=ACCENT_BLUE).pack(side="left", padx=15, pady=10)
                ctk.CTkLabel(row, text=f"🔥 -{cal} kcal", font=("Inter", 13, "bold"), text_color=ACCENT_GREEN).pack(side="left", padx=10)
                btn_del = ctk.CTkButton(row, text="Delete", width=70, height=28, corner_radius=8, fg_color=ACCENT_RED, hover_color="#DC2626", text_color="white", font=("Inter", 12, "bold"), command=lambda i=item.get('id'): delete_log_ui(i, is_workout=True))
                btn_del.pack(side="right", padx=15)
            else:
                name = item.get('food', 'Unknown').replace('_', ' ').title()
                cal = item.get('calories', 0)
                g = round(item.get('weight_g', 0), 1)
                ctk.CTkLabel(row, text=f"🍽️ {name}", font=("Inter", 14, "bold"), text_color=TEXT_MAIN).pack(side="left", padx=15, pady=10)
                ctk.CTkLabel(row, text=f"{g}g  •  +{cal} kcal", font=("Inter", 13), text_color=TEXT_MUTED).pack(side="left", padx=10)
                btn_del = ctk.CTkButton(row, text="Delete", width=70, height=28, corner_radius=8, fg_color=ACCENT_RED, hover_color="#DC2626", text_color="white", font=("Inter", 12, "bold"), command=lambda i=item.get('id'): delete_log_ui(i, is_workout=False))
                btn_del.pack(side="right", padx=15)
            
    except Exception as e:
        ctk.CTkLabel(scroll_logs, text="⚠️ Error fetching logs.", text_color=ACCENT_RED).pack(pady=10)

    animate_dashboard_metric(bar_cal, lbl_cal_val, last_known_cal, net_cal, target_cal, "{} kcal")
    animate_dashboard_metric(bar_water, lbl_water_val, last_known_water, water, target_hyd, "{} ml")
    animate_dashboard_metric(bar_pro, lbl_pro_txt, last_known_pro, pro, 150.0, "{}g")
    animate_dashboard_metric(bar_fat, lbl_fat_txt, last_known_fat, fat, 70.0, "{}g")
    animate_dashboard_metric(bar_carb, lbl_carb_txt, last_known_carb, carb, 250.0, "{}g")
    
    last_known_cal, last_known_water = net_cal, water
    last_known_pro, last_known_fat, last_known_carb = pro, fat, carb

def add_water():
    nutrition.log_water(current_user, 250) 
    populate_home() 

def submit_workout():
    ex = exercise_dropdown_var.get()
    try:
        duration = float(ent_duration.get())
        if duration <= 0: raise ValueError
        burn_rate = EXERCISE_RATES.get(ex, 5.0)
        cal_burned = int(burn_rate * duration)
        nutrition.log_workout(current_user, ex, cal_burned)
        messagebox.showinfo("Workout Logged!", f"Great job! 💦\nYou burned 🔥 {cal_burned} kcal.")
        ent_duration.delete(0, 'end')
        show_screen("home") 
    except: messagebox.showerror("Error", "Please enter a valid number of minutes.")

# ==========================================
# WIZARD LOGIC FUNCTIONS 
# ==========================================
def calculate_preview_calories():
    prof = auth.get_user_profile(current_user) or {}
    gender = prof.get('gender', 'Male')
    
    w = wizard_data['weight']
    h = wizard_data['height']
    a = wizard_data['age']
    act = wizard_data['activity_mult']
    
    # Mifflin-St Jeor Equation
    if gender == 'Male':
        bmr = (10 * w) + (6.25 * h) - (5 * a) + 5
    else:
        bmr = (10 * w) + (6.25 * h) - (5 * a) - 161
        
    tdee = bmr * act
    
    if wizard_data['goal'] == 'Maintain':
        target_cal = tdee
    else:
        tw = wizard_data['target_weight']
        mo = wizard_data['months']
        if mo <= 0: mo = 1 # Safety net
        
        weight_diff = tw - w 
        total_cal_diff = weight_diff * 7700 # 7700 kcal per kg of fat
        daily_cal_adj = total_cal_diff / (mo * 30)
        target_cal = tdee + daily_cal_adj
        
    return max(1200, int(target_cal)) # Never suggest starvation diets!

def animate_slide(frame_out, frame_in, direction="next"):
    steps = 15
    delay = 10 
    
    start_in = 1.5 if direction == "next" else -0.5
    target_out = -0.5 if direction == "next" else 1.5
    
    frame_in.place(relx=start_in, rely=0.45, anchor="center")

    def step(i):
        if i <= steps:
            p = i / steps
            relx_out = 0.5 + (target_out - 0.5) * p
            relx_in = start_in + (0.5 - start_in) * p
            frame_out.place(relx=relx_out, rely=0.45, anchor="center")
            frame_in.place(relx=relx_in, rely=0.45, anchor="center")
            root.after(delay, step, i+1)
        else:
            frame_out.place_forget()
            
    step(1)

def go_next_slide(step_idx):
    global current_slide_idx
    try:
        if step_idx == 0:
            wizard_data['age'] = float(ent_wiz_age.get())
            next_idx = 1
        elif step_idx == 1:
            wizard_data['height'] = float(ent_wiz_h.get())
            next_idx = 2
        elif step_idx == 2:
            wizard_data['weight'] = float(ent_wiz_w.get())
            next_idx = 3
        elif step_idx == 3:  # <--- FIXED: Handles Activity level slide transition
            next_idx = 4
        elif step_idx == 5:
            wizard_data['target_weight'] = float(ent_wiz_tw.get())
            next_idx = 6
            
        animate_slide(wizard_slides[current_slide_idx], wizard_slides[next_idx], "next")
        current_slide_idx = next_idx
        wizard_progress.set((current_slide_idx + 1) / len(wizard_slides))
        
    except ValueError:
        messagebox.showerror("Invalid Input", "Please enter a valid number.")

def go_prev_slide(target_idx=None):
    global current_slide_idx
    prev_idx = target_idx if target_idx is not None else current_slide_idx - 1
    if prev_idx >= 0:
        animate_slide(wizard_slides[current_slide_idx], wizard_slides[prev_idx], "prev")
        current_slide_idx = prev_idx
        wizard_progress.set((current_slide_idx + 1) / len(wizard_slides))

def set_activity_and_next(mult, level):
    wizard_data['activity_mult'] = mult
    wizard_data['activity_level'] = level
    go_next_slide(3) # Move to slide 4 (Goal selection)

def select_goal(goal_type):
    global current_slide_idx
    wizard_data['goal'] = goal_type
    if goal_type == "Maintain":
        wizard_data['target_weight'] = wizard_data['weight']
        wizard_data['months'] = 0
        trigger_analysis() # Skip directly to analytics
    else:
        animate_slide(wizard_slides[current_slide_idx], wizard_slides[5], "next")
        current_slide_idx = 5
        wizard_progress.set((current_slide_idx + 1) / len(wizard_slides))

def set_timeline_and_analyze(months):
    wizard_data['months'] = months
    trigger_analysis()

def trigger_analysis():
    global current_slide_idx
    animate_slide(wizard_slides[current_slide_idx], wizard_slides[7], "next")
    current_slide_idx = 7
    wizard_progress.set(1.0)
    
    # Hide results initially
    lbl_result.pack_forget()
    btn_save_final.pack_forget()
    
    # Animation Sequence
    def step1():
        lbl_analyze.configure(text="🔍 Analyzing your biometric data...", text_color=TEXT_MUTED)
        root.after(800, step2)
        
    def step2():
        lbl_analyze.configure(text="🧬 Calculating Basal Metabolic Rate (BMR)...")
        root.after(800, step3)
        
    def step3():
        lbl_analyze.configure(text="⚡ Factoring Activity Levels...")
        root.after(800, step4)
        
    def step4():
        lbl_analyze.configure(text="📈 Projecting Timeline Calorie Shift...")
        root.after(800, show_result)
        
    def show_result():
        target_cal = calculate_preview_calories()
        lbl_analyze.configure(text="✨ Optimization Complete!", text_color=ACCENT_GREEN)
        lbl_result.configure(text=f"{target_cal} kcal / day")
        lbl_result.pack(pady=10)
        btn_save_final.pack(pady=20)
        
    root.after(400, step1)

def save_wizard_goals():
    try:
        h = wizard_data['height']
        w = wizard_data['weight']
        tw = wizard_data['target_weight']
        mo = wizard_data['months']
        act = wizard_data['activity_level']
        
        # Save standard profile data
        auth.update_profile(current_user, h, w, act, tw, mo)
        
        # Sneakily inject Age into Firebase directly so we don't have to rewrite auth.py!
        ref = auth.db.reference(f'users/{current_user}/profile')
        ref.update({'age': wizard_data['age']})
        
        # Override the calories with our new, smarter Mifflin-St Jeor calculation
        ref.update({'target_calories': calculate_preview_calories()})
        
        messagebox.showinfo("Success", "✨ Your customized goals have been saved!")
        show_screen("home")
    except Exception as e:
        messagebox.showerror("Error", f"Failed to save goals: {e}")

def start_wizard():
    view_mode_container.pack_forget()
    wizard_container.pack(fill="both", expand=True, pady=(20, 0))
    wizard_progress.pack(fill="x", padx=40, pady=30)
    
    global current_slide_idx
    for slide in wizard_slides: slide.place_forget()
    
    current_slide_idx = 0
    wizard_progress.set(0.1)
    wizard_slides[0].place(relx=0.5, rely=0.45, anchor="center")

def populate_goals():
    prof = auth.get_user_profile(current_user) or {}
    
    # Pre-fill data if available
    ent_wiz_age.delete(0, 'end'); ent_wiz_age.insert(0, str(prof.get('age', '20')))
    ent_wiz_h.delete(0, 'end'); ent_wiz_h.insert(0, str(prof.get('height_cm', '170.0')))
    ent_wiz_w.delete(0, 'end'); ent_wiz_w.insert(0, str(prof.get('weight_kg', '70.0')))
    ent_wiz_tw.delete(0, 'end'); ent_wiz_tw.insert(0, str(prof.get('target_weight_kg', '70.0')))
    
    # Update View Mode Summary
    lbl_summary_stats.configure(text=f"Height: {prof.get('height_cm', 'N/A')}cm  |  Weight: {prof.get('weight_kg', 'N/A')}kg  |  Age: {prof.get('age', 'N/A')}")
    lbl_summary_target.configure(text=f"Target: {prof.get('target_weight_kg', 'N/A')}kg")
    lbl_summary_cal.configure(text=f"Current Daily Target: {prof.get('target_calories', 'N/A')} kcal")
    
    # Show view mode, hide wizard
    wizard_container.pack_forget()
    wizard_progress.pack_forget()
    view_mode_container.pack(fill="both", expand=True, pady=20)

# ==========================================
# MEME ENGINE 
# ==========================================
def get_meme_data(user_goal, success):
    if success:
        bg_color = "#059669" 
        img_name = f"meme_{user_goal}_success.png"
        if user_goal == "lose": emoji, title, meme_text = "🗡️🔥", "SHREDDED!", "Calorie deficit achieved."
        elif user_goal == "gain": emoji, title, meme_text = "🦍📈", "GAINS!", "Muscles incoming!"
        else: emoji, title, meme_text = "🧘‍♂️⚖️", "BALANCED!", "Perfectly balanced."
    else:
        bg_color = "#B91C1C" 
        img_name = f"meme_{user_goal}_fail.png"
        if user_goal == "lose": emoji, title, meme_text = "🍔👀", "MISSION FAILED", "Accidental bulk started."
        elif user_goal == "gain": emoji, title, meme_text = "🦴💨", "WHERE ARE THE Cals?!", "Bro, do you even eat?"
        else: emoji, title, meme_text = "🤹‍♂️📉", "WOBBLY TODAY", "Back to balance tomorrow!"
    return bg_color, img_name, emoji, title, meme_text

def trigger_meme_animation(date_str, net_cal, target_cal, user_goal, force_fail=False):
    success = False
    if not force_fail:
        if user_goal == "lose" and net_cal <= target_cal: success = True
        elif user_goal == "gain" and net_cal >= target_cal: success = True
        elif user_goal == "maintain" and abs(net_cal - target_cal) <= 200: success = True
    
    bg_color, img_name, emoji, title, meme_text = get_meme_data(user_goal, success)
    win = ctk.CTkToplevel(root)
    win.title(f"Mission Update")
    win.attributes('-topmost', True)
    win.configure(fg_color=bg_color)
    win.geometry("450x450")
    
    try:
        my_img = ctk.CTkImage(Image.open(img_name), size=(200, 200))
        ctk.CTkLabel(win, image=my_img, text="").pack(pady=(30, 10))
    except Exception:
        ctk.CTkLabel(win, text=emoji, font=("Inter", 80)).pack(pady=(40, 10))
        
    ctk.CTkLabel(win, text=title, font=("Inter", 24, "bold"), text_color="white").pack(pady=10)
    ctk.CTkLabel(win, text=meme_text, font=("Inter", 16), text_color="white", justify="center").pack(pady=10)
    ctk.CTkButton(win, text="Awesome", fg_color="white", text_color="black", hover_color="#E2E8F0", font=("Inter", 16, "bold"), command=win.destroy).pack(pady=10)

def change_month(delta):
    global current_view_month, current_view_year
    current_view_month += delta
    if current_view_month > 12: current_view_month = 1; current_view_year += 1
    elif current_view_month < 1: current_view_month = 12; current_view_year -= 1
    populate_progress(reset_to_current=False) 

def view_past_meme(date_str, net_cal, target, user_goal):
    for widget in stat_panel.winfo_children(): widget.destroy()
    success = False
    if user_goal == "lose" and net_cal <= target: success = True
    elif user_goal == "gain" and net_cal >= target: success = True
    elif user_goal == "maintain" and abs(net_cal - target) <= 200: success = True
        
    bg_color, img_name, emoji, title, meme_text = get_meme_data(user_goal, success)
    stat_panel.configure(fg_color=bg_color)
    ctk.CTkLabel(stat_panel, text=date_str, font=("Inter", 16, "bold"), text_color="white").pack(pady=(20, 5))
    
    try:
        my_img = ctk.CTkImage(Image.open(img_name), size=(130, 130))
        ctk.CTkLabel(stat_panel, image=my_img, text="").pack(pady=10)
    except:
        ctk.CTkLabel(stat_panel, text=emoji, font=("Inter", 60)).pack(pady=10)
        
    ctk.CTkLabel(stat_panel, text=title, font=("Inter", 16, "bold"), text_color="white").pack()
    ctk.CTkLabel(stat_panel, text=meme_text, font=("Inter", 12), text_color="white", justify="center").pack(pady=5)
    ctk.CTkLabel(stat_panel, text=f"Net: {net_cal} kcal", font=("Inter", 14, "bold"), text_color="white").pack(pady=5)
    ctk.CTkButton(stat_panel, text="⬅ Back", height=35, fg_color="white", text_color="black", hover_color="#E2E8F0", font=("Inter", 14, "bold"), command=lambda: populate_progress(reset_to_current=False)).pack(side="bottom", pady=20)

def populate_progress(reset_to_current=False):
    global current_view_month, current_view_year
    if reset_to_current:
        now = datetime.now()
        current_view_month, current_view_year = now.month, now.year

    for widget in cal_grid.winfo_children(): widget.destroy()
    for widget in stat_panel.winfo_children(): widget.destroy()
    stat_panel.configure(fg_color=CARD_COLOR) 
    
    profile = auth.get_user_profile(current_user) or {}
    target = profile.get('target_calories', 2000)
    weight, target_weight = float(profile.get('weight_kg', 70)), float(profile.get('target_weight_kg', 70))
    user_goal = "lose" if target_weight < weight else ("gain" if target_weight > weight else "maintain")
    
    history = nutrition.get_historical_progress(current_user)
    month_name = calendar.month_name[current_view_month]
    cal_data = calendar.monthcalendar(current_view_year, current_view_month)
    lbl_cal_month.configure(text=f"{month_name} {current_view_year}")
    
    total_days = len(history)
    success_days = 0
    for date_str, data in history.items():
        n = data["eaten"] - data["burned"]
        if user_goal == "lose" and n <= target: success_days += 1
        elif user_goal == "gain" and n >= target: success_days += 1
        elif user_goal == "maintain" and abs(n - target) <= 200: success_days += 1

    ctk.CTkLabel(stat_panel, text="All-Time\nStats", font=("Inter", 20, "bold"), text_color=TEXT_MAIN).pack(pady=(30, 20))
    ctk.CTkLabel(stat_panel, text="Days Logged", font=("Inter", 14), text_color=TEXT_MUTED).pack(pady=(20, 5))
    ctk.CTkLabel(stat_panel, text=f"{total_days}", font=("Inter", 32, "bold"), text_color=TEXT_MAIN).pack()
    ctk.CTkLabel(stat_panel, text="Missions Passed", font=("Inter", 14), text_color=TEXT_MUTED).pack(pady=(30, 5))
    ctk.CTkLabel(stat_panel, text=f"{success_days}", font=("Inter", 32, "bold"), text_color=ACCENT_GREEN).pack()
    
    for i, day in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
        ctk.CTkLabel(cal_grid, text=day, font=("Inter", 14, "bold"), text_color=TEXT_MUTED).grid(row=0, column=i, padx=5, pady=(10, 15))
        cal_grid.grid_columnconfigure(i, weight=1, minsize=50)

    now = datetime.now()
    is_current_real_month = (current_view_year == now.year and current_view_month == now.month)

    row_idx = 1
    for week in cal_data:
        for col_idx, day in enumerate(week):
            if day != 0:
                date_str = f"{current_view_year}-{current_view_month:02d}-{day:02d}"
                btn_color, btn_text_color, border_width, border_color = "transparent", TEXT_MAIN, 1, BORDER_COLOR
                is_clickable = False
                net_cal = 0
                
                if is_current_real_month and day == now.day:
                    border_color, border_width = ACCENT_BLUE, 2
                
                if date_str in history:
                    net_cal = history[date_str]["eaten"] - history[date_str]["burned"]
                    is_clickable = True; border_width = 0 
                    if user_goal == "lose" and net_cal <= target: btn_color = ACCENT_GREEN
                    elif user_goal == "gain" and net_cal >= target: btn_color = ACCENT_GREEN
                    elif user_goal == "maintain" and abs(net_cal - target) <= 200: btn_color = ACCENT_GREEN
                    else: btn_color = ACCENT_RED
                
                day_btn = ctk.CTkButton(cal_grid, text=str(day), width=50, height=50, corner_radius=12, font=("Inter", 15, "bold"), fg_color=btn_color, text_color=btn_text_color, border_width=border_width, border_color=border_color, hover_color="#475569")
                if is_clickable: day_btn.configure(command=lambda d=date_str, n=net_cal, t=target, g=user_goal: view_past_meme(d, n, t, g))
                day_btn.grid(row=row_idx, column=col_idx, padx=5, pady=5)
        row_idx += 1

# ==========================================
# CAMERA & EMBEDDED KIOSK SCANNER 
# ==========================================
camera_shared_data = {
    "latest_frame": None,
    "detected": None,
    "confidence": 0.0,
    "live_weight": 0.0,
    "running": False
}

def camera_reader_thread():
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    
    while camera_shared_data["running"]:
        ret, frame = cap.read()
        if ret:
            camera_shared_data["latest_frame"] = frame
    cap.release()

def heavy_worker_thread():
    global current_plate_weight
    while camera_shared_data["running"]:
        if camera_shared_data["latest_frame"] is not None:
            try: raw_weight = scale.get_food_weight()
            except: raw_weight = 0.0
            
            camera_shared_data["live_weight"] = max(0.0, raw_weight - current_plate_weight)
            
            frame_copy = camera_shared_data["latest_frame"].copy()
            results = model(frame_copy, imgsz=224, verbose=False)
            
            found_detected = None
            found_conf = 0.0
            for r in results:
                if r.probs is not None and float(r.probs.top1conf) > 0.4:
                    found_detected = model.names[r.probs.top1]
                    found_conf = float(r.probs.top1conf)
                    
            camera_shared_data["detected"] = found_detected
            camera_shared_data["confidence"] = found_conf
            
        time.sleep(0.1) 

def launch_camera():
    global current_plate_weight
    current_plate_weight = 0.0 
    
    camera_shared_data["detected"] = None
    camera_shared_data["confidence"] = 0.0
    camera_shared_data["live_weight"] = 0.0
    camera_shared_data["latest_frame"] = None
    camera_shared_data["running"] = True
    
    threading.Thread(target=camera_reader_thread, daemon=True).start()
    threading.Thread(target=heavy_worker_thread, daemon=True).start()

    cam_win = ctk.CTkToplevel(root)
    cam_win.title("Live Food Scanner")
    cam_win.geometry("900x550")
    cam_win.attributes('-topmost', True)
    cam_win.configure(fg_color=BG_COLOR)
    
    vid_frame = ctk.CTkFrame(cam_win, fg_color=CARD_COLOR, corner_radius=15)
    vid_frame.pack(side="left", fill="both", expand=True, padx=20, pady=20)
    lbl_video = ctk.CTkLabel(vid_frame, text="Loading Camera...", text_color=TEXT_MUTED, font=("Inter", 16))
    lbl_video.pack(fill="both", expand=True)

    ctrl_frame = ctk.CTkFrame(cam_win, width=300, fg_color=CARD_COLOR, corner_radius=15)
    ctrl_frame.pack(side="right", fill="y", padx=(0, 20), pady=20)
    ctrl_frame.pack_propagate(False)

    ctk.CTkLabel(ctrl_frame, text="AI Scanner", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(20, 10))

    lbl_status_badge = ctk.CTkLabel(ctrl_frame, text="Scanning...", font=("Inter", 14, "bold"), fg_color="#334155", text_color="white", corner_radius=15, height=35, width=200)
    lbl_status_badge.pack(pady=10)

    ctk.CTkLabel(ctrl_frame, text="Live Weight:", font=("Inter", 14), text_color=TEXT_MUTED).pack(pady=(20, 0))
    lbl_weight_disp = ctk.CTkLabel(ctrl_frame, text="0.0 g", font=("Inter", 48, "bold"), text_color="#F59E0B")
    lbl_weight_disp.pack(pady=0)
    
    lbl_tare_disp = ctk.CTkLabel(ctrl_frame, text="", font=("Inter", 12), text_color=TEXT_MUTED)
    lbl_tare_disp.pack(pady=(0, 20))

    def btn_tare_action():
        global current_plate_weight
        current_plate_weight += camera_shared_data["live_weight"]
    
    def btn_untare_action():
        global current_plate_weight
        current_plate_weight = 0.0

    def btn_log_auto():
        detected = camera_shared_data["detected"]
        if detected and detected in food_db:
            weight = camera_shared_data["live_weight"]
            close_camera()
            finalize_logging(detected, weight)
        else:
            messagebox.showwarning("Warning", "Item not recognized or not in database.")

    def btn_log_manual():
        detected = camera_shared_data["detected"]
        if detected and detected in food_db:
            close_camera()
            win = ctk.CTkInputDialog(text=f"Enter weight for {detected} (grams):", title="Manual Input")
            try:
                ans = win.get_input()
                weight = float(ans) if ans else 100.0
            except: weight = 100.0
            finalize_logging(detected, weight)
        else:
            messagebox.showwarning("Warning", "Item not recognized or not in database.")

    def close_camera():
        camera_shared_data["running"] = False
        cam_win.destroy()

    ctk.CTkButton(ctrl_frame, text="⚖️ Tare Plate", height=45, fg_color="#475569", hover_color="#334155", font=("Inter", 15, "bold"), command=btn_tare_action).pack(fill="x", padx=20, pady=5)
    ctk.CTkButton(ctrl_frame, text="🔄 Reset Scale", height=45, fg_color="transparent", border_width=1, border_color="#475569", text_color=TEXT_MUTED, hover_color="#334155", font=("Inter", 15, "bold"), command=btn_untare_action).pack(fill="x", padx=20, pady=(0, 20))
    
    ctk.CTkButton(ctrl_frame, text="✅ Quick Log (Auto)", height=55, fg_color=ACCENT_GREEN, hover_color="#059669", font=("Inter", 16, "bold"), command=btn_log_auto).pack(fill="x", padx=20, pady=5)
    ctk.CTkButton(ctrl_frame, text="⌨️ Manual Entry", height=45, fg_color=ACCENT_BLUE, hover_color="#2563EB", font=("Inter", 15, "bold"), command=btn_log_manual).pack(fill="x", padx=20, pady=5)
    
    ctk.CTkButton(ctrl_frame, text="Close Scanner", height=35, fg_color="transparent", text_color=ACCENT_RED, hover_color="#334155", font=("Inter", 14), command=close_camera).pack(side="bottom", pady=20)

    def update_ui_loop():
        if not camera_shared_data["running"]: return
        
        frame = camera_shared_data["latest_frame"]
        if frame is not None:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb_frame)
            img = img.resize((540, 400), Image.Resampling.LANCZOS)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(540, 400))
            
            lbl_video.configure(image=ctk_img, text="")
            lbl_video.image = ctk_img 

        detected = camera_shared_data["detected"]
        live_weight = camera_shared_data["live_weight"]
        
        lbl_weight_disp.configure(text=f"{live_weight:.1f} g")
        
        if current_plate_weight > 0: lbl_tare_disp.configure(text=f"(Tare Active: -{current_plate_weight:.1f}g)")
        else: lbl_tare_disp.configure(text="")

        if detected:
            if detected in food_db:
                lbl_status_badge.configure(text=f"✅ {detected.title()}", fg_color=ACCENT_GREEN)
            else:
                lbl_status_badge.configure(text=f"❌ {detected.title()} (Not in DB)", fg_color=ACCENT_RED)
        else:
            lbl_status_badge.configure(text="Scanning...", fg_color="#334155")

        cam_win.after(30, update_ui_loop) 

    update_ui_loop()
    cam_win.protocol("WM_DELETE_WINDOW", close_camera)


def track_popup():
    win = ctk.CTkToplevel(root)
    win.title("Track Food"); win.geometry("320x240"); win.attributes('-topmost', True)
    win.configure(fg_color=BG_COLOR)
    
    def l_cam(): win.destroy(); launch_camera()
    def l_pic(): win.destroy(); launch_upload()
            
    ctk.CTkButton(win, text="📷 Live Scanner", height=60, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=l_cam).pack(pady=(30, 10), padx=20, fill="x")
    ctk.CTkButton(win, text="🖼️ Upload Photo", height=60, font=("Inter", 16, "bold"), fg_color="#F59E0B", hover_color="#D97706", command=l_pic).pack(pady=10, padx=20, fill="x")


def launch_upload():
    filepath = filedialog.askopenfilename()
    if not filepath: return
    results = model(filepath)
    detected = None
    for r in results:
        if r.probs is not None and float(r.probs.top1conf) > 0.4:
            detected = model.names[r.probs.top1]; break 
            
    if detected: 
        if detected in food_db:
            win = ctk.CTkInputDialog(text=f"Enter weight for {detected} (grams):", title="Manual Input")
            try: ans = win.get_input(); grams = float(ans) if ans else 100.0
            except: grams = 100.0
            finalize_logging(detected, grams)
        else:
            messagebox.showwarning("AI Alert", f"'{detected}' detected but not in database!")

# ==========================================
# 4. START BUILD THE APP LAYOUT & GUI
# ==========================================
root = ctk.CTk()
root.title("Smart Nutrition Kiosk")
root.geometry("1024x600") 
root.configure(fg_color=BG_COLOR)

frame_auth = ctk.CTkFrame(root, corner_radius=0, fg_color=BG_COLOR)
frame_auth.pack(fill="both", expand=True)

auth_card = ctk.CTkFrame(frame_auth, corner_radius=24, fg_color=CARD_COLOR, width=420, height=600)
auth_card.place(relx=0.5, rely=0.5, anchor="center")
auth_card.pack_propagate(False)

ctk.CTkLabel(auth_card, text="🍏 Smart Nutrition", font=("Inter", 30, "bold"), text_color=TEXT_MAIN).pack(pady=(45, 10))

lbl_auth_mode = ctk.CTkLabel(auth_card, text="Log In", font=("Inter", 18, "bold"), text_color=ACCENT_BLUE)
lbl_auth_mode.pack(pady=(0, 10))

login_view = ctk.CTkFrame(auth_card, fg_color="transparent")
signup_view = ctk.CTkFrame(auth_card, fg_color="transparent")

def switch_to_signup():
    login_view.pack_forget()
    signup_view.pack(fill="both", expand=True, padx=20)
    lbl_auth_mode.configure(text="Sign Up", text_color=ACCENT_GREEN)

def switch_to_login():
    signup_view.pack_forget()
    login_view.pack(fill="both", expand=True, padx=20)
    lbl_auth_mode.configure(text="Log In", text_color=ACCENT_BLUE) 

ent_login_user = ctk.CTkEntry(login_view, placeholder_text="Username", height=48, width=320, font=("Inter", 15), corner_radius=12, border_color=BORDER_COLOR, fg_color=INPUT_BG, text_color=TEXT_MAIN)
ent_login_user.pack(pady=(25, 12))

ent_login_pass = ctk.CTkEntry(login_view, placeholder_text="Password", height=48, width=320, font=("Inter", 15), show="*", corner_radius=12, border_color=BORDER_COLOR, fg_color=INPUT_BG, text_color=TEXT_MAIN)
ent_login_pass.pack(pady=12)

def attempt_login():
    global current_user, has_seen_meme_today
    global last_known_cal, last_known_water, last_known_pro, last_known_fat, last_known_carb
    u, p = ent_login_user.get(), ent_login_pass.get()
    
    if auth.login(u, p):
        current_user = u
        has_seen_meme_today = False
        last_known_cal = last_known_water = last_known_pro = last_known_fat = last_known_carb = 0
        ent_login_user.delete(0, 'end'); ent_login_pass.delete(0, 'end')
        frame_auth.pack_forget()
        sidebar.pack(side="left", fill="y") 
        content_frame.pack(side="right", fill="both", expand=True)
        show_screen("home")
    else: 
        messagebox.showerror("Error", "Invalid username or password.")

ctk.CTkButton(login_view, text="Log In", height=50, width=320, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", corner_radius=12, command=attempt_login).pack(pady=(25, 15))
ctk.CTkButton(login_view, text="Don't have an account? SIGN UP", height=30, fg_color="transparent", text_color=ACCENT_GREEN, hover_color="#1E293B", font=("Inter", 13, "bold"), command=switch_to_signup).pack()

ent_signup_user = ctk.CTkEntry(signup_view, placeholder_text="Choose Username", height=48, width=320, font=("Inter", 15), corner_radius=12, border_color=BORDER_COLOR, fg_color=INPUT_BG, text_color=TEXT_MAIN)
ent_signup_user.pack(pady=(15, 10))

ent_signup_pass = ctk.CTkEntry(signup_view, placeholder_text="Choose Password", height=48, width=320, font=("Inter", 15), show="*", corner_radius=12, border_color=BORDER_COLOR, fg_color=INPUT_BG, text_color=TEXT_MAIN)
ent_signup_pass.pack(pady=10)

ent_signup_confirm = ctk.CTkEntry(signup_view, placeholder_text="Confirm Password", height=48, width=320, font=("Inter", 15), show="*", corner_radius=12, border_color=BORDER_COLOR, fg_color=INPUT_BG, text_color=TEXT_MAIN)
ent_signup_confirm.pack(pady=10)

gender_var = ctk.StringVar(value="Select Gender")
opt_gender = ctk.CTkOptionMenu(signup_view, variable=gender_var, values=["Male", "Female"], height=48, width=320, font=("Inter", 15), corner_radius=12, fg_color=INPUT_BG, button_color=BORDER_COLOR, button_hover_color="#475569", text_color=TEXT_MAIN)
opt_gender.pack(pady=(10, 10))

def attempt_register():
    global current_user, has_seen_meme_today
    global last_known_cal, last_known_water, last_known_pro, last_known_fat, last_known_carb

    u, p1, p2, gen = ent_signup_user.get(), ent_signup_pass.get(), ent_signup_confirm.get(), gender_var.get()
    
    if not u or not p1:
        messagebox.showerror("Error", "Please fill out all fields.")
        return
    if p1 != p2:
        messagebox.showerror("Error", "Passwords do not match!")
        return
    if gen == "Select Gender":
        messagebox.showerror("Error", "Please select your gender.")
        return
        
    try:
        if auth.register(u, p1, gen):
            messagebox.showinfo("Welcome!", f"Account created! Welcome to Smart Nutrition, {u}!")
            ent_signup_user.delete(0, 'end'); ent_signup_pass.delete(0, 'end'); ent_signup_confirm.delete(0, 'end')
            gender_var.set("Select Gender")
            
            current_user = u
            has_seen_meme_today = False
            last_known_cal = last_known_water = last_known_pro = last_known_fat = last_known_carb = 0
            
            frame_auth.pack_forget()
            sidebar.pack(side="left", fill="y") 
            content_frame.pack(side="right", fill="both", expand=True)
            show_screen("home")
            
        else:
            messagebox.showerror("Error", "Username already exists. Please pick a new one.")
    except TypeError:
        messagebox.showerror("Database Error", "Please make sure you updated auth.py to accept gender!")

ctk.CTkButton(signup_view, text="Register Account", height=50, width=320, font=("Inter", 16, "bold"), fg_color=ACCENT_GREEN, hover_color="#059669", corner_radius=12, command=attempt_register).pack(pady=(15, 10))
ctk.CTkButton(signup_view, text="Back to Login", height=30, fg_color="transparent", text_color=TEXT_MUTED, hover_color="#1E293B", font=("Inter", 13), command=switch_to_login).pack()

login_view.pack(fill="both", expand=True, padx=20)

sidebar = ctk.CTkFrame(root, width=220, corner_radius=0, fg_color=CARD_COLOR)
sidebar.pack_propagate(False)
content_frame = ctk.CTkFrame(root, corner_radius=0, fg_color=BG_COLOR)

ctk.CTkLabel(sidebar, text="🍏 Menu", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(30, 40), anchor="w", padx=20)
btn_home = ctk.CTkButton(sidebar, text="🏠  Dashboard", height=50, corner_radius=10, fg_color="transparent", text_color=TEXT_MAIN, font=("Inter", 16), anchor="w", command=lambda: show_screen("home"))
btn_home.pack(fill="x", padx=10, pady=5)
btn_goals = ctk.CTkButton(sidebar, text="🎯  My Goals", height=50, corner_radius=10, fg_color="transparent", text_color=TEXT_MAIN, font=("Inter", 16), anchor="w", command=lambda: show_screen("goals"))
btn_goals.pack(fill="x", padx=10, pady=5)
btn_workout = ctk.CTkButton(sidebar, text="💪  Log Workout", height=50, corner_radius=10, fg_color="transparent", text_color=TEXT_MAIN, font=("Inter", 16), anchor="w", command=lambda: show_screen("workout"))
btn_workout.pack(fill="x", padx=10, pady=5)
btn_progress = ctk.CTkButton(sidebar, text="📅  History", height=50, corner_radius=10, fg_color="transparent", text_color=TEXT_MAIN, font=("Inter", 16), anchor="w", command=lambda: show_screen("progress"))
btn_progress.pack(fill="x", padx=10, pady=5)
btn_track = ctk.CTkButton(sidebar, text="➕ TRACK FOOD", height=60, corner_radius=15, fg_color=ACCENT_GREEN, hover_color="#059669", font=("Inter", 16, "bold"), text_color="white", command=track_popup)
btn_track.pack(side="bottom", fill="x", padx=15, pady=30)

# IMPORTANT: Frame Creation must happen BEFORE attaching UI elements to them!
frame_home = ctk.CTkFrame(content_frame, fg_color="transparent")
frame_goals = ctk.CTkFrame(content_frame, fg_color="transparent")
frame_workout = ctk.CTkFrame(content_frame, fg_color="transparent")
frame_progress = ctk.CTkFrame(content_frame, fg_color="transparent")

# ==========================================
# 5. DASHBOARD UI SETUP
# ==========================================
header_row = ctk.CTkFrame(frame_home, fg_color="transparent")
header_row.pack(fill="x", pady=(0, 10))
ctk.CTkLabel(header_row, text="Today's Overview", font=("Inter", 28, "bold"), text_color=TEXT_MAIN).pack(side="left")

hero_row = ctk.CTkFrame(frame_home, fg_color="transparent")
hero_row.pack(fill="x", pady=(0, 15))
hero_row.columnconfigure(0, weight=1); hero_row.columnconfigure(1, weight=1)

cal_card = ctk.CTkFrame(hero_row, fg_color=CARD_COLOR, corner_radius=15)
cal_card.grid(row=0, column=0, sticky="ew", padx=(0, 10))
ctk.CTkLabel(cal_card, text="🔥 Daily Calories", font=("Inter", 16, "bold"), text_color=TEXT_MUTED).pack(anchor="w", padx=20, pady=(15, 0))
lbl_cal_val = ctk.CTkLabel(cal_card, text="0 kcal", font=("Inter", 32, "bold"), text_color=TEXT_MAIN)
lbl_cal_val.pack(anchor="w", padx=20, pady=(5, 5))
bar_cal = ctk.CTkProgressBar(cal_card, height=14, progress_color=ACCENT_RED, fg_color="#334155"); bar_cal.set(0); bar_cal.pack(fill="x", padx=20, pady=(0, 20))

water_card = ctk.CTkFrame(hero_row, fg_color=CARD_COLOR, corner_radius=15)
water_card.grid(row=0, column=1, sticky="ew", padx=(10, 0))
w_top = ctk.CTkFrame(water_card, fg_color="transparent")
w_top.pack(fill="x", padx=20, pady=(15, 0))
ctk.CTkLabel(w_top, text="💧 Hydration", font=("Inter", 16, "bold"), text_color=TEXT_MUTED).pack(side="left")
ctk.CTkButton(w_top, text="+ 250ml", width=80, height=28, corner_radius=14, font=("Inter", 12, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=add_water).pack(side="right")
lbl_water_val = ctk.CTkLabel(water_card, text="0 ml", font=("Inter", 32, "bold"), text_color=TEXT_MAIN); lbl_water_val.pack(anchor="w", padx=20, pady=(5, 5))
bar_water = ctk.CTkProgressBar(water_card, height=14, progress_color=ACCENT_BLUE, fg_color="#334155"); bar_water.set(0); bar_water.pack(fill="x", padx=20, pady=(0, 20))

macro_card = ctk.CTkFrame(frame_home, fg_color=CARD_COLOR, corner_radius=15)
macro_card.pack(fill="x", pady=(0, 15)); macro_card.columnconfigure((0,1,2), weight=1)

p_frame = ctk.CTkFrame(macro_card, fg_color="transparent"); p_frame.grid(row=0, column=0, padx=20, pady=15, sticky="ew")
ctk.CTkLabel(p_frame, text="Protein", font=("Inter", 14), text_color=TEXT_MUTED).pack(anchor="w")
lbl_pro_txt = ctk.CTkLabel(p_frame, text="0g", font=("Inter", 24, "bold"), text_color=TEXT_MAIN); lbl_pro_txt.pack(anchor="w", pady=(0,5))
bar_pro = ctk.CTkProgressBar(p_frame, height=10, progress_color=ACCENT_GREEN, fg_color="#334155"); bar_pro.set(0); bar_pro.pack(fill="x")

f_frame = ctk.CTkFrame(macro_card, fg_color="transparent"); f_frame.grid(row=0, column=1, padx=20, pady=15, sticky="ew")
ctk.CTkLabel(f_frame, text="Fats", font=("Inter", 14), text_color=TEXT_MUTED).pack(anchor="w")
lbl_fat_txt = ctk.CTkLabel(f_frame, text="0g", font=("Inter", 24, "bold"), text_color=TEXT_MAIN); lbl_fat_txt.pack(anchor="w", pady=(0,5))
bar_fat = ctk.CTkProgressBar(f_frame, height=10, progress_color="#F59E0B", fg_color="#334155"); bar_fat.set(0); bar_fat.pack(fill="x")

c_frame = ctk.CTkFrame(macro_card, fg_color="transparent"); c_frame.grid(row=0, column=2, padx=20, pady=15, sticky="ew")
ctk.CTkLabel(c_frame, text="Carbs", font=("Inter", 14), text_color=TEXT_MUTED).pack(anchor="w")
lbl_carb_txt = ctk.CTkLabel(c_frame, text="0g", font=("Inter", 24, "bold"), text_color=TEXT_MAIN); lbl_carb_txt.pack(anchor="w", pady=(0,5))
bar_carb = ctk.CTkProgressBar(c_frame, height=10, progress_color=ACCENT_BLUE, fg_color="#334155"); bar_carb.set(0); bar_carb.pack(fill="x")

meals_card = ctk.CTkFrame(frame_home, fg_color=CARD_COLOR, corner_radius=15)
meals_card.pack(fill="both", expand=True)
ctk.CTkLabel(meals_card, text="📝 Activity Log", font=("Inter", 18, "bold"), text_color=TEXT_MAIN).pack(anchor="w", padx=20, pady=(15, 10))
scroll_logs = ctk.CTkScrollableFrame(meals_card, fg_color="transparent"); scroll_logs.pack(fill="both", expand=True, padx=10, pady=(0, 10))

# ==========================================
# 6. GOALS UI SETUP (Wizard + View Mode)
# ==========================================
ctk.CTkLabel(frame_goals, text="My Goals", font=("Inter", 28, "bold"), text_color=TEXT_MAIN).pack(anchor="w", pady=(0, 20))
g_card = ctk.CTkFrame(frame_goals, fg_color=CARD_COLOR, corner_radius=20)
g_card.pack(fill="both", expand=True)

# 1. View Mode Container
view_mode_container = ctk.CTkFrame(g_card, fg_color="transparent")
ctk.CTkLabel(view_mode_container, text="Current Profile", font=("Inter", 20, "bold"), text_color=TEXT_MAIN).pack(pady=(20, 10))
lbl_summary_stats = ctk.CTkLabel(view_mode_container, text="...", font=("Inter", 16), text_color=TEXT_MUTED)
lbl_summary_stats.pack(pady=5)
lbl_summary_target = ctk.CTkLabel(view_mode_container, text="...", font=("Inter", 16, "bold"), text_color=ACCENT_BLUE)
lbl_summary_target.pack(pady=5)
lbl_summary_cal = ctk.CTkLabel(view_mode_container, text="...", font=("Inter", 18, "bold"), text_color=ACCENT_GREEN)
lbl_summary_cal.pack(pady=(15, 30))
ctk.CTkButton(view_mode_container, text="⚙️ Update Goals", height=50, width=250, font=("Inter", 16, "bold"), fg_color="#475569", hover_color="#334155", command=start_wizard).pack()

# 2. Wizard Container
wizard_container = ctk.CTkFrame(g_card, fg_color="transparent")
wizard_progress = ctk.CTkProgressBar(g_card, height=10, progress_color=ACCENT_GREEN, fg_color="#334155")

# Slide 0: Age
slide0 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide0, text="🎂 How old are you?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ent_wiz_age = ctk.CTkEntry(slide0, height=50, width=200, font=("Inter", 20), justify="center", placeholder_text="Years")
ent_wiz_age.pack(pady=(0, 30))
ctk.CTkButton(slide0, text="Next ➔", height=45, width=200, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=lambda: go_next_slide(0)).pack()
wizard_slides.append(slide0)

# Slide 1: Height
slide1 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide1, text="📐 What is your height?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ent_wiz_h = ctk.CTkEntry(slide1, height=50, width=200, font=("Inter", 20), justify="center", placeholder_text="cm")
ent_wiz_h.pack(pady=(0, 30))
btn_box1 = ctk.CTkFrame(slide1, fg_color="transparent"); btn_box1.pack()
ctk.CTkButton(btn_box1, text="⬅ Back", height=45, width=90, fg_color="#475569", hover_color="#334155", font=("Inter", 14), command=lambda: go_prev_slide(0)).pack(side="left", padx=5)
ctk.CTkButton(btn_box1, text="Next ➔", height=45, width=100, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=lambda: go_next_slide(1)).pack(side="left", padx=5)
wizard_slides.append(slide1)

# Slide 2: Current Weight
slide2 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide2, text="⚖️ What is your current weight?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ent_wiz_w = ctk.CTkEntry(slide2, height=50, width=200, font=("Inter", 20), justify="center", placeholder_text="kg")
ent_wiz_w.pack(pady=(0, 30))
btn_box2 = ctk.CTkFrame(slide2, fg_color="transparent"); btn_box2.pack()
ctk.CTkButton(btn_box2, text="⬅ Back", height=45, width=90, fg_color="#475569", hover_color="#334155", font=("Inter", 14), command=lambda: go_prev_slide(1)).pack(side="left", padx=5)
ctk.CTkButton(btn_box2, text="Next ➔", height=45, width=100, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=lambda: go_next_slide(2)).pack(side="left", padx=5)
wizard_slides.append(slide2)

# Slide 3: Activity Level
slide3 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide3, text="🏃 How active are you?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ctk.CTkButton(slide3, text="Sedentary (Desk Job)", height=40, width=250, font=("Inter", 15), fg_color="#334155", hover_color="#475569", command=lambda: set_activity_and_next(1.2, 1)).pack(pady=5)
ctk.CTkButton(slide3, text="Light (Exercise 1-3 days)", height=40, width=250, font=("Inter", 15), fg_color="#334155", hover_color="#475569", command=lambda: set_activity_and_next(1.375, 2)).pack(pady=5)
ctk.CTkButton(slide3, text="Moderate (Exercise 3-5 days)", height=40, width=250, font=("Inter", 15), fg_color="#334155", hover_color="#475569", command=lambda: set_activity_and_next(1.55, 3)).pack(pady=5)
ctk.CTkButton(slide3, text="Active (Exercise 6-7 days)", height=40, width=250, font=("Inter", 15), fg_color="#334155", hover_color="#475569", command=lambda: set_activity_and_next(1.725, 4)).pack(pady=5)
ctk.CTkButton(slide3, text="⬅ Back", height=35, width=100, fg_color="transparent", text_color=TEXT_MUTED, hover_color="#1E293B", command=lambda: go_prev_slide(2)).pack(pady=(15, 0))
wizard_slides.append(slide3)

# Slide 4: Choose Goal Type
slide4 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide4, text="🎯 What is your primary objective?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ctk.CTkButton(slide4, text="📉 Lose Weight", height=50, width=250, font=("Inter", 16, "bold"), fg_color=ACCENT_RED, hover_color="#DC2626", command=lambda: select_goal("Lose")).pack(pady=5)
ctk.CTkButton(slide4, text="⚖️ Maintain Weight", height=50, width=250, font=("Inter", 16, "bold"), fg_color="#F59E0B", hover_color="#D97706", command=lambda: select_goal("Maintain")).pack(pady=5)
ctk.CTkButton(slide4, text="📈 Gain Weight", height=50, width=250, font=("Inter", 16, "bold"), fg_color=ACCENT_GREEN, hover_color="#059669", command=lambda: select_goal("Gain")).pack(pady=5)
ctk.CTkButton(slide4, text="⬅ Back", height=35, width=100, fg_color="transparent", text_color=TEXT_MUTED, hover_color="#1E293B", command=lambda: go_prev_slide(3)).pack(pady=(20, 0))
wizard_slides.append(slide4)

# Slide 5: Target Weight
slide5 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide5, text="🏆 What is your target weight?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ent_wiz_tw = ctk.CTkEntry(slide5, height=50, width=200, font=("Inter", 20), justify="center", placeholder_text="kg")
ent_wiz_tw.pack(pady=(0, 30))
btn_box5 = ctk.CTkFrame(slide5, fg_color="transparent"); btn_box5.pack()
ctk.CTkButton(btn_box5, text="⬅ Back", height=45, width=90, fg_color="#475569", hover_color="#334155", font=("Inter", 14), command=lambda: go_prev_slide(4)).pack(side="left", padx=5)
ctk.CTkButton(btn_box5, text="Next ➔", height=45, width=100, font=("Inter", 16, "bold"), fg_color=ACCENT_BLUE, hover_color="#2563EB", command=lambda: go_next_slide(5)).pack(side="left", padx=5)
wizard_slides.append(slide5)

# Slide 6: Timeline (Fixed Options)
slide6 = ctk.CTkFrame(wizard_container, fg_color="transparent")
ctk.CTkLabel(slide6, text="⏳ How much time do we have?", font=("Inter", 24, "bold"), text_color=TEXT_MAIN).pack(pady=(0, 20))
ctk.CTkButton(slide6, text="6 Months", height=50, width=250, font=("Inter", 16, "bold"), fg_color="#334155", hover_color="#475569", command=lambda: set_timeline_and_analyze(6.0)).pack(pady=5)
ctk.CTkButton(slide6, text="1 Year", height=50, width=250, font=("Inter", 16, "bold"), fg_color="#334155", hover_color="#475569", command=lambda: set_timeline_and_analyze(12.0)).pack(pady=5)
ctk.CTkButton(slide6, text="2 Years", height=50, width=250, font=("Inter", 16, "bold"), fg_color="#334155", hover_color="#475569", command=lambda: set_timeline_and_analyze(24.0)).pack(pady=5)
ctk.CTkButton(slide6, text="⬅ Back", height=35, width=100, fg_color="transparent", text_color=TEXT_MUTED, hover_color="#1E293B", command=lambda: go_prev_slide(5)).pack(pady=(20, 0))
wizard_slides.append(slide6)

# Slide 7: Analytics & Confirmation
slide7 = ctk.CTkFrame(wizard_container, fg_color="transparent")
lbl_analyze = ctk.CTkLabel(slide7, text="Initializing...", font=("Inter", 20, "bold"), text_color=TEXT_MUTED)
lbl_analyze.pack(pady=(0, 20))
lbl_result = ctk.CTkLabel(slide7, text="", font=("Inter", 48, "bold"), text_color=TEXT_MAIN)
btn_save_final = ctk.CTkButton(slide7, text="Confirm & Save Goals ✅", height=55, width=250, font=("Inter", 18, "bold"), fg_color=ACCENT_GREEN, hover_color="#059669", command=save_wizard_goals)
ctk.CTkButton(slide7, text="Start Over", height=35, width=100, fg_color="transparent", text_color=TEXT_MUTED, hover_color="#1E293B", command=start_wizard).pack(side="bottom", pady=(20, 0))
wizard_slides.append(slide7)

# ==========================================
# 7. WORKOUT UI SETUP
# ==========================================
ctk.CTkLabel(frame_workout, text="Log Workout", font=("Inter", 28, "bold"), text_color=TEXT_MAIN).pack(anchor="w", pady=(0, 20))
w_card = ctk.CTkFrame(frame_workout, fg_color=CARD_COLOR, corner_radius=20)
w_card.pack(fill="both", expand=True)
ctk.CTkLabel(w_card, text="🏃‍♂️💨", font=("Inter", 60)).pack(pady=(50, 20))
ctk.CTkLabel(w_card, text="Select Activity:", font=("Inter", 14), text_color=TEXT_MUTED).pack(pady=(10,5))
exercise_list = list(EXERCISE_RATES.keys())
exercise_dropdown_var = ctk.StringVar(value=exercise_list[0])
opt_exercise = ctk.CTkOptionMenu(w_card, variable=exercise_dropdown_var, values=exercise_list, height=45, width=250, fg_color=INPUT_BG, button_color=BORDER_COLOR, button_hover_color="#475569", font=("Inter", 16))
opt_exercise.pack(pady=5)
ctk.CTkLabel(w_card, text="Duration (Minutes):", font=("Inter", 14), text_color=TEXT_MUTED).pack(pady=(20,5))
ent_duration = ctk.CTkEntry(w_card, placeholder_text="e.g. 30", height=45, width=250, border_width=1, border_color=BORDER_COLOR, fg_color=INPUT_BG, font=("Inter", 16), justify="center")
ent_duration.pack(pady=5)
ctk.CTkButton(w_card, text="Log Workout", fg_color=ACCENT_BLUE, hover_color="#2563EB", height=50, font=("Inter", 16, "bold"), command=submit_workout).pack(pady=40)

# ==========================================
# 8. PROGRESS UI SETUP
# ==========================================
prog_header = ctk.CTkFrame(frame_progress, fg_color="transparent")
prog_header.pack(fill="x", pady=(0, 15))
ctk.CTkLabel(prog_header, text="History & Progress", font=("Inter", 28, "bold"), text_color=TEXT_MAIN).pack(side="left")

nav_frame = ctk.CTkFrame(prog_header, fg_color="transparent")
nav_frame.pack(side="right")
btn_prev_month = ctk.CTkButton(nav_frame, text="◀", width=40, height=40, corner_radius=20, fg_color=CARD_COLOR, hover_color="#334155", command=lambda: change_month(-1)).pack(side="left", padx=10)
lbl_cal_month = ctk.CTkLabel(nav_frame, text="Month Year", font=("Inter", 20, "bold"), text_color=ACCENT_BLUE, width=150)
lbl_cal_month.pack(side="left")
btn_next_month = ctk.CTkButton(nav_frame, text="▶", width=40, height=40, corner_radius=20, fg_color=CARD_COLOR, hover_color="#334155", command=lambda: change_month(1)).pack(side="left", padx=10)

prog_body = ctk.CTkFrame(frame_progress, fg_color="transparent")
prog_body.pack(fill="both", expand=True)
stat_panel = ctk.CTkFrame(prog_body, fg_color=CARD_COLOR, corner_radius=20, width=220)
stat_panel.pack(side="left", fill="y", padx=(0, 20))
stat_panel.pack_propagate(False)
cal_grid = ctk.CTkFrame(prog_body, fg_color=CARD_COLOR, corner_radius=20)
cal_grid.pack(side="right", fill="both", expand=True)

# Ignition
root.mainloop()