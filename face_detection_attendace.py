# -*- coding: utf-8 -*-
import os, sys, time, threading, signal, hashlib, urllib.request, requests
from datetime import datetime
import cv2, numpy as np
import dlib
import face_recognition
import face_recognition_models
from PIL import ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True

# === CONFIG ===
image_folder   = 'images'
camera_url     = 'http://192.168.1.86/jpg'
unknown_folder = 'unknown_faces'
alerts_enabled = threading.Event()
alerts_enabled.set()

TELEGRAM_BOT_TOKEN = "8124309656:AAGLidGsVHZHnqNA0c5UCNDDQK_GkWoXNJc"
TELEGRAM_CHAT_ID   = "6209678025"
TELEGRAM_API_URL   = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

# === SETUP ===
os.makedirs(unknown_folder, exist_ok=True)

# Load known faces
images, classNames = [], []
for file in os.listdir(image_folder):
    if file.lower().endswith(('.jpg', '.jpeg', '.png')):
        img_path = os.path.join(image_folder, file)
        img = cv2.imread(img_path)
        if img is not None:
            images.append(img)
            classNames.append(os.path.splitext(file)[0])
        else:
            print(f"⚠️ Warning: Failed to load image {img_path}")

def findEncodings(img_list):
    enc_list = []
    for img in img_list:
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        enc = face_recognition.face_encodings(rgb)
        if enc:
            enc_list.append(enc[0])
        else:
            print("⚠️ Warning: No face found in one of the known images.")
    return enc_list

encodeListKnown = findEncodings(images)
print(f" Loaded {len(encodeListKnown)} known faces.")

# === TELEGRAM HELPERS ===
def tg_send_message(text):
    try:
        requests.post(f"{TELEGRAM_API_URL}/sendMessage",
                      json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "Markdown"},
                      timeout=10)
        time.sleep(0.3)
    except Exception as e:
        print(f" Telegram message exception: {e}")

def tg_send_photo(photo_path, caption=""):
    try:
        with open(photo_path, 'rb') as photo:
            requests.post(f"{TELEGRAM_API_URL}/sendPhoto",
                          data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption},
                          files={"photo": photo},
                          timeout=15)
            time.sleep(0.5)
    except Exception as e:
        print(f" Telegram photo exception: {e}")

# === ATTENDANCE TRACKING ===
seen_names, seen_hashes = set(), set()
lock = threading.Lock()

def notify_attendance(name, crop=None):
    if not alerts_enabled.is_set():
        return

    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if name == "Unknown":
        caption = f" *Unknown person detected!*\n `{ts}`"
        if crop is not None:
            crop = np.ascontiguousarray(crop)
            crop_hash = hashlib.md5(crop.tobytes()).hexdigest()
            with lock:
                if crop_hash not in seen_hashes:
                    seen_hashes.add(crop_hash)
                    filename = f"unknown_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
                    path = os.path.join(unknown_folder, filename)
                    cv2.imwrite(path, crop)
                    threading.Thread(target=tg_send_photo, args=(path, caption), daemon=True).start()
    else:
        with lock:
            if name not in seen_names:
                seen_names.add(name)
                message = f"✅ *{name}* marked present!\n `{ts}`"
                threading.Thread(target=tg_send_message, args=(message,), daemon=True).start()

# === TELEGRAM BOT THREAD ===
def telegram_bot():
    offset = None
    print("🤖 Telegram bot running...")
    while True:
        try:
            params = {"timeout": 10}
            if offset:
                params["offset"] = offset
            r = requests.get(f"{TELEGRAM_API_URL}/getUpdates", params=params, timeout=15)
            data = r.json()
            if not data.get("ok"):
                print(" Telegram API returned not ok")
                time.sleep(5)
                continue

            for update in data.get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message", {})
                chat_id = str(msg.get("chat", {}).get("id"))
                text = msg.get("text", "").strip()

                if chat_id != TELEGRAM_CHAT_ID:
                    threading.Thread(target=tg_send_message, args=(" Unauthorized access.",), daemon=True).start()
                    continue

                # Command handling
                if text == "/start":
                    threading.Thread(target=tg_send_message, args=("👋 Welcome to *AI Surveillance Bot*!\nType /help for commands.",), daemon=True).start()
                elif text == "/help":
                    help_msg = ("📋 *Commands:*\n"
                                "`/photo` – Capture live image\n"
                                "`/status` – System status\n"
                                "`/unknowns` – Show last unknowns\n"
                                "`/knowns` – Show known faces\n"
                                "`/reset` – Clear attendance memory\n"
                                "`/stop_alerts` – Disable alerts\n"
                                "`/start_alerts` – Enable alerts")
                    threading.Thread(target=tg_send_message, args=(help_msg,), daemon=True).start()
                elif text == "/photo":
                    try:
                        with urllib.request.urlopen(camera_url, timeout=5) as resp:
                            img = cv2.imdecode(np.frombuffer(resp.read(), np.uint8), -1)
                        cv2.imwrite("temp.jpg", img)
                        threading.Thread(target=tg_send_photo, args=("temp.jpg", "📸 Live Snapshot"), daemon=True).start()
                    except Exception:
                        threading.Thread(target=tg_send_message, args=(" Could not fetch camera image.",), daemon=True).start()
                elif text == "/status":
                    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    status_msg = (f"📡 *System Status:*\n"
                                  f"`Time:` {now}\n"
                                  f"`Camera:` {camera_url}\n"
                                  f"`Known:` {len(classNames)} faces\n"
                                  f"`Alerts:` {'Enabled' if alerts_enabled.is_set() else 'Disabled'}")
                    threading.Thread(target=tg_send_message, args=(status_msg,), daemon=True).start()
                elif text == "/unknowns":
                    files = sorted(os.listdir(unknown_folder), reverse=True)[:5]
                    for f in files:
                        threading.Thread(target=tg_send_photo, args=(os.path.join(unknown_folder, f),), daemon=True).start()
                elif text == "/knowns":
                    knowns_msg = "🧠 *Known Users:*\n" + "\n".join(f"• `{name}`" for name in classNames)
                    threading.Thread(target=tg_send_message, args=(knowns_msg,), daemon=True).start()
                elif text == "/reset":
                    with lock:
                        seen_names.clear()
                        seen_hashes.clear()
                    threading.Thread(target=tg_send_message, args=("🔄 Attendance memory cleared.",), daemon=True).start()
                elif text == "/stop_alerts":
                    alerts_enabled.clear()
                    threading.Thread(target=tg_send_message, args=("🔕 Alerts disabled.",), daemon=True).start()
                elif text == "/start_alerts":
                    alerts_enabled.set()
                    threading.Thread(target=tg_send_message, args=("🔔 Alerts enabled.",), daemon=True).start()
                else:
                    threading.Thread(target=tg_send_message, args=("❓ Unknown command. Type /help.",), daemon=True).start()

        except Exception as e:
            print(f"⚠️ Telegram bot error: {e}")
            time.sleep(5)

# === GRACEFUL SHUTDOWN ===
def signal_handler(sig, frame):
    print("\n Exiting gracefully...")
    cv2.destroyAllWindows()
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

# === START BOT THREAD ===
threading.Thread(target=telegram_bot, daemon=True).start()

# === MAIN CAMERA LOOP ===
frame_skip = 2
frame_count = 0

while True:
    frame_count += 1
    try:
        with urllib.request.urlopen(camera_url, timeout=5) as resp:
            frame = cv2.imdecode(np.frombuffer(resp.read(), np.uint8), -1)
    except Exception as e:
        print(f"❌ Camera error: {e}")
        time.sleep(1)
        continue

    if frame_count % frame_skip != 0:
        cv2.imshow('🛡️ ESP32-CAM Feed (Press Q to quit)', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
        continue

    # Face recognition
    small = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    faces = face_recognition.face_locations(rgb)
    encs  = face_recognition.face_encodings(rgb, faces)

    for encodeFace, (top, right, bottom, left) in zip(encs, faces):
        matches = face_recognition.compare_faces(encodeListKnown, encodeFace, tolerance=0.6)
        faceDis = face_recognition.face_distance(encodeListKnown, encodeFace)

        y1, x2, y2, x1 = top*4, right*4, bottom*4, left*4
        crop = frame[y1:y2, x1:x2]

        if not any(matches):
            notify_attendance("Unknown", crop)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
            cv2.putText(frame, "Unknown", (x1 + 6, y2 - 6), cv2.FONT_HERSHEY_COMPLEX, 1, (0, 0, 255), 2)
        else:
            idx = np.argmin(faceDis)
            name = classNames[idx].upper()
            notify_attendance(name)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(frame, name, (x1 + 6, y2 - 6), cv2.FONT_HERSHEY_COMPLEX, 1, (255, 255, 255), 2)

    cv2.imshow('🛡️ ESP32-CAM Feed (Press Q to quit)', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cv2.destroyAllWindows()