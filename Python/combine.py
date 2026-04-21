# import socket
# import numpy as np
# import cv2
# import time
# import threading
# import speech_recognition as sr
# import pyttsx3
# import wave
# import tempfile
# import os

# # ================= CONFIG =================
# LOCAL_IP = "0.0.0.0"

# CAM_PORT = 5000
# AUDIO_PORT = 5005

# ESP32_IP = "192.168.137.5"
# SERVO_PORT = 6002
# ESP32_TTS_PORT = 6001

# CAM_WIDTH  = 160
# CAM_HEIGHT = 120

# # ================= SOCKET =================
# sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_cam.bind((LOCAL_IP, CAM_PORT))

# sock_audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_audio.bind((LOCAL_IP, AUDIO_PORT))

# sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_tts   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# # ================= FACE =================
# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
# )

# # ================= SERVO =================
# current_pan  = 90
# current_tilt = 90

# SERVO_STEP = 1
# SERVO_DEADZONE = 15
# SERVO_INTERVAL = 0.05
# last_servo_time = 0

# # ================= AUDIO =================
# recognizer = sr.Recognizer()
# buffer = np.array([], dtype=np.int16)

# SAMPLE_RATE = 16000
# NOISE_THRESHOLD = 250
# GAIN = 1.5

# is_speaking = False

# # ================= RESPON =================
# BMO_RESPONSES = {
#     "halo": "Halooo! BMO senang bertemu kamu!",
#     "hai": "Haiii! Kamu apa kabar?",
#     "siapa kamu": "BMO adalah robot kecil yang lucu!",
#     "sedih": "Jangan sedih ya, BMO di sini!",
#     "marah": "Ups, jangan marah ya!",
#     "terima kasih": "Sama-sama! BMO senang membantu!",
# }

# # ================= TTS =================
# def resample_audio(audio, orig_sr, target_sr=16000):
#     if orig_sr == target_sr:
#         return audio
#     num_samples = int(len(audio) * target_sr / orig_sr)
#     return np.interp(
#         np.linspace(0, len(audio), num_samples),
#         np.arange(len(audio)),
#         audio.astype(np.float32)
#     ).astype(np.int16)

# def generate_tts(text):
#     try:
#         tmp = os.path.join(tempfile.gettempdir(), "tts.wav")

#         engine = pyttsx3.init()
#         engine.setProperty('rate', 170)
#         engine.save_to_file(text, tmp)
#         engine.runAndWait()

#         with wave.open(tmp, 'rb') as wf:
#             sr = wf.getframerate()
#             ch = wf.getnchannels()
#             raw = wf.readframes(wf.getnframes())

#         audio = np.frombuffer(raw, dtype=np.int16)

#         if ch == 2:
#             audio = audio[::2]

#         audio = resample_audio(audio, sr, 16000)
#         audio = (audio.astype(np.float32) * 0.6).astype(np.int16)

#         os.remove(tmp)
#         return audio.tobytes()

#     except Exception as e:
#         print("TTS Error:", e)
#         return None

# def send_tts(text):
#     global is_speaking
#     is_speaking = True

#     data = generate_tts(text)
#     if data:
#         for i in range(0, len(data), 1400):
#             sock_tts.sendto(data[i:i+1400], (ESP32_IP, ESP32_TTS_PORT))
#             time.sleep(0.04)

#     time.sleep(0.3)
#     is_speaking = False

# def find_response(text):
#     for key in BMO_RESPONSES:
#         if key in text:
#             return BMO_RESPONSES[key]
#     return "BMO mendengar kamu!"

# # ============================================================
# # THREAD 1: CAMERA + FACE + SERVO
# # ============================================================
# def camera_thread():
#     global current_pan, current_tilt, last_servo_time

#     frames = {}
#     frame_counter = 0

#     while True:
#         data, _ = sock_cam.recvfrom(2048)

#         if len(data) < 5:
#             continue
#         if data[0] != 0xAA or data[1] != 0x55:
#             continue

#         frameID = data[2]
#         totalPackets = data[3]
#         packetIndex = data[4]
#         payload = data[5:]

#         if frameID not in frames:
#             frames[frameID] = [None] * totalPackets

#         frames[frameID][packetIndex] = payload

#         if all(p is not None for p in frames[frameID]):
#             jpg = b''.join(frames[frameID])
#             del frames[frameID]

#             img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
#             if img is None:
#                 continue

#             frame_counter += 1

#             gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
#             faces = face_cascade.detectMultiScale(gray, 1.3, 5)

#             if len(faces) > 0:
#                 (x, y, w, h) = max(faces, key=lambda f: f[2]*f[3])

#                 cx = x + w//2
#                 cy = y + h//2

#                 offset_x = cx - (CAM_WIDTH // 2)
#                 offset_y = cy - (CAM_HEIGHT // 2)

#                 if abs(offset_x) > SERVO_DEADZONE:
#                     current_pan += -SERVO_STEP if offset_x > 0 else SERVO_STEP

#                 if abs(offset_y) > SERVO_DEADZONE:
#                     current_tilt += -SERVO_STEP if offset_y > 0 else SERVO_STEP

#                 current_pan  = max(0, min(180, current_pan))
#                 current_tilt = max(0, min(180, current_tilt))

#                 cv2.rectangle(img, (x,y), (x+w,y+h), (0,255,0), 2)

#             # ===== SERVO SEND =====
#             now = time.time()
#             if now - last_servo_time > SERVO_INTERVAL:
#                 servo_data = bytes([int(current_pan), int(current_tilt)])
#                 sock_servo.sendto(servo_data, (ESP32_IP, SERVO_PORT))
#                 last_servo_time = now

#             cv2.imshow("Robot Cam", img)
#             if cv2.waitKey(1) == 27:
#                 break

# # ============================================================
# # THREAD 2: AUDIO + SPEECH + RESPONSE
# # ============================================================
# def audio_thread():
#     global buffer

#     while True:
#         data, _ = sock_audio.recvfrom(2048)

#         if is_speaking:
#             continue

#         audio = np.frombuffer(data, dtype=np.int16).copy()

#         audio[np.abs(audio) < NOISE_THRESHOLD] = 0
#         audio = audio.astype(np.float32) * GAIN
#         audio = audio - np.mean(audio)
#         audio = np.tanh(audio / 30000.0) * 30000
#         audio = audio.astype(np.int16)

#         buffer = np.concatenate((buffer, audio))

#         if len(buffer) > SAMPLE_RATE * 1.2:
#             chunk = buffer[:SAMPLE_RATE]
#             buffer = buffer[SAMPLE_RATE:]

#             audio_data = sr.AudioData(chunk.tobytes(), SAMPLE_RATE, 2)

#             try:
#                 text = recognizer.recognize_google(audio_data, language="id-ID")
#                 print("[USER]:", text)

#                 response = find_response(text.lower())
#                 print("[BMO]:", response)

#                 threading.Thread(target=send_tts, args=(response,), daemon=True).start()

#             except:
#                 print("[...] tidak dikenali")

# # ================= MAIN =================
# print("SYSTEM STARTED...")

# threading.Thread(target=camera_thread, daemon=True).start()
# threading.Thread(target=audio_thread, daemon=True).start()

# while True:
#     time.sleep(1)







# Versi 2 (Berhasil tapi agak susah untuk command BMOnya)
# import socket
# import numpy as np
# import cv2
# import time
# import threading
# import speech_recognition as sr
# import pyttsx3
# import wave
# import tempfile
# import os

# # ================= CONFIG =================
# LOCAL_IP = "0.0.0.0"

# CAM_PORT = 5000
# AUDIO_PORT = 5005

# ESP32_IP = "192.168.137.5"
# SERVO_PORT = 6002
# ESP32_TTS_PORT = 6001

# CAM_WIDTH  = 160
# CAM_HEIGHT = 120

# # ================= SOCKET =================
# sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_cam.bind((LOCAL_IP, CAM_PORT))

# sock_audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_audio.bind((LOCAL_IP, AUDIO_PORT))

# sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_tts   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# # ================= FACE =================
# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
# )

# # ================= SERVO =================
# current_pan  = 90
# current_tilt = 90

# SERVO_STEP = 1
# SERVO_DEADZONE = 15
# SERVO_INTERVAL = 0.05
# last_servo_time = 0

# # ================= AUDIO =================
# recognizer = sr.Recognizer()
# buffer = np.array([], dtype=np.int16)

# SAMPLE_RATE = 16000
# MIN_VOLUME = 500   # threshold deteksi suara

# is_speaking = False

# # ================= RESPON =================
# BMO_RESPONSES = {
#     "halo": "Halooo! BMO senang bertemu kamu!",
#     "hai": "Haiii! Kamu apa kabar?",
#     "siapa kamu": "BMO adalah robot kecil yang lucu!",
#     "sedih": "Jangan sedih ya, BMO di sini!",
#     "marah": "Ups, jangan marah ya!",
#     "terima kasih": "Sama-sama! BMO senang membantu!",
# }

# # ================= TTS =================
# def resample_audio(audio, orig_sr, target_sr=16000):
#     if orig_sr == target_sr:
#         return audio
#     num_samples = int(len(audio) * target_sr / orig_sr)
#     return np.interp(
#         np.linspace(0, len(audio), num_samples),
#         np.arange(len(audio)),
#         audio.astype(np.float32)
#     ).astype(np.int16)

# def generate_tts(text):
#     try:
#         tmp = os.path.join(tempfile.gettempdir(), "tts.wav")

#         engine = pyttsx3.init()
#         engine.setProperty('rate', 170)
#         engine.save_to_file(text, tmp)
#         engine.runAndWait()

#         with wave.open(tmp, 'rb') as wf:
#             sr = wf.getframerate()
#             ch = wf.getnchannels()
#             raw = wf.readframes(wf.getnframes())

#         audio = np.frombuffer(raw, dtype=np.int16)

#         if ch == 2:
#             audio = audio[::2]

#         audio = resample_audio(audio, sr, 16000)
#         audio = (audio.astype(np.float32) * 0.6).astype(np.int16)

#         os.remove(tmp)
#         return audio.tobytes()

#     except Exception as e:
#         print("TTS Error:", e)
#         return None

# def send_tts(text):
#     global is_speaking
#     is_speaking = True

#     data = generate_tts(text)
#     if data:
#         for i in range(0, len(data), 1400):
#             sock_tts.sendto(data[i:i+1400], (ESP32_IP, ESP32_TTS_PORT))
#             time.sleep(0.04)

#     time.sleep(0.3)
#     is_speaking = False

# def find_response(text):
#     for key in BMO_RESPONSES:
#         if key in text:
#             return BMO_RESPONSES[key]
#     return "BMO mendengar kamu!"

# # ============================================================
# # THREAD 1: CAMERA + FACE + SERVO (TIDAK DIUBAH)
# # ============================================================
# def camera_thread():
#     global current_pan, current_tilt, last_servo_time

#     frames = {}

#     while True:
#         data, _ = sock_cam.recvfrom(2048)

#         if len(data) < 5:
#             continue
#         if data[0] != 0xAA or data[1] != 0x55:
#             continue

#         frameID = data[2]
#         totalPackets = data[3]
#         packetIndex = data[4]
#         payload = data[5:]

#         if frameID not in frames:
#             frames[frameID] = [None] * totalPackets

#         frames[frameID][packetIndex] = payload

#         if all(p is not None for p in frames[frameID]):
#             jpg = b''.join(frames[frameID])
#             del frames[frameID]

#             img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
#             if img is None:
#                 continue

#             gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
#             faces = face_cascade.detectMultiScale(gray, 1.3, 5)

#             if len(faces) > 0:
#                 (x, y, w, h) = max(faces, key=lambda f: f[2]*f[3])

#                 cx = x + w//2
#                 cy = y + h//2

#                 offset_x = cx - (CAM_WIDTH // 2)
#                 offset_y = cy - (CAM_HEIGHT // 2)

#                 if abs(offset_x) > SERVO_DEADZONE:
#                     current_pan += -SERVO_STEP if offset_x > 0 else SERVO_STEP

#                 if abs(offset_y) > SERVO_DEADZONE:
#                     current_tilt += -SERVO_STEP if offset_y > 0 else SERVO_STEP

#                 current_pan  = max(0, min(180, current_pan))
#                 current_tilt = max(0, min(180, current_tilt))

#                 cv2.rectangle(img, (x,y), (x+w,y+h), (0,255,0), 2)

#             now = time.time()
#             if now - last_servo_time > SERVO_INTERVAL:
#                 servo_data = bytes([int(current_pan), int(current_tilt)])
#                 sock_servo.sendto(servo_data, (ESP32_IP, SERVO_PORT))
#                 last_servo_time = now

#             cv2.imshow("Robot Cam", img)
#             if cv2.waitKey(1) == 27:
#                 break

# # ============================================================
# # THREAD 2: AUDIO + SPEECH (FIXED)
# # ============================================================
# # def audio_thread():
# #     global buffer

# #     while True:
# #         data, _ = sock_audio.recvfrom(2048)

# #         if is_speaking:
# #             continue

# #         audio = np.frombuffer(data, dtype=np.int16)

# #         # TANPA preprocessing aneh
# #         buffer = np.concatenate((buffer, audio))

# #         # buffer 2 detik
# #         if len(buffer) > SAMPLE_RATE * 2:
# #             chunk = buffer[:SAMPLE_RATE * 2]
# #             buffer = buffer[SAMPLE_RATE * 2:]

# #             volume = np.mean(np.abs(chunk))
# #             print("Volume:", volume)

# #             # skip kalau terlalu kecil (noise)
# #             if volume < MIN_VOLUME:
# #                 continue

# #             audio_data = sr.AudioData(chunk.tobytes(), SAMPLE_RATE, 2)

# #             try:
# #                 text = recognizer.recognize_google(audio_data, language="id-ID")
# #                 print("[USER]:", text)

# #                 response = find_response(text.lower())
# #                 print("[BMO]:", response)

# #                 threading.Thread(
# #                     target=send_tts,
# #                     args=(response,),
# #                     daemon=True
# #                 ).start()

# #             except Exception as e:
# #                 print("[STT FAIL]", e)



# def audio_thread():
#     global buffer

#     recording = False
#     silence_counter = 0

#     SILENCE_LIMIT = 10   # jumlah frame diam untuk stop (~0.5 detik)
#     CHUNK_SIZE = 1024

#     temp_buffer = []

#     while True:
#         data, _ = sock_audio.recvfrom(2048)

#         if is_speaking:
#             continue

#         audio = np.frombuffer(data, dtype=np.int16)

#         volume = np.mean(np.abs(audio))
#         print("Volume:", volume)

#         # ================= START RECORD =================
#         if volume > 600 and not recording:
#             print(">> START SPEAK")
#             recording = True
#             temp_buffer = []
#             silence_counter = 0

#         # ================= RECORDING =================
#         if recording:
#             temp_buffer.append(audio)

#             if volume < 400:
#                 silence_counter += 1
#             else:
#                 silence_counter = 0

#             # ================= STOP RECORD =================
#             if silence_counter > SILENCE_LIMIT:
#                 print(">> END SPEAK")

#                 recording = False
#                 silence_counter = 0

#                 full_audio = np.concatenate(temp_buffer)

#                 # minimal durasi (hindari noise pendek)
#                 if len(full_audio) < SAMPLE_RATE * 0.5:
#                     continue

#                 audio_data = sr.AudioData(
#                     full_audio.tobytes(),
#                     SAMPLE_RATE,
#                     2
#                 )

#                 try:
#                     text = recognizer.recognize_google(
#                         audio_data,
#                         language="id-ID"
#                     )
#                     print("[USER]:", text)

#                     response = find_response(text.lower())
#                     print("[BMO]:", response)

#                     threading.Thread(
#                         target=send_tts,
#                         args=(response,),
#                         daemon=True
#                     ).start()

#                 except Exception as e:
#                     print("[STT FAIL]", e)

# # ================= MAIN =================
# print("SYSTEM STARTED...")

# threading.Thread(target=camera_thread, daemon=True).start()
# threading.Thread(target=audio_thread, daemon=True).start()

# while True:
#     time.sleep(1)





# Versi 3 (pakai referensi lama, speech recognition masih kurang gacor tapi bisa dikit2 kalau di spam commandnya)
# import socket
# import numpy as np
# import cv2
# import time
# import threading
# import speech_recognition as sr
# import pyttsx3
# import wave
# import tempfile
# import os
# import queue

# # ================= CONFIG =================
# LOCAL_IP = "0.0.0.0"

# CAM_PORT = 5000
# AUDIO_PORT = 5005

# ESP32_IP = "192.168.137.5"
# SERVO_PORT = 6002
# ESP32_TTS_PORT = 6001

# CAM_WIDTH  = 160
# CAM_HEIGHT = 120

# SAMPLE_RATE = 16000

# # ================= SOCKET =================
# sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_cam.bind((LOCAL_IP, CAM_PORT))

# sock_audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_audio.bind((LOCAL_IP, AUDIO_PORT))

# sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_tts   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# # ================= QUEUE AUDIO =================
# audio_queue = queue.Queue(maxsize=200)

# # ================= FACE =================
# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
# )

# # ================= SERVO =================
# current_pan  = 90
# current_tilt = 90

# SERVO_STEP = 1
# SERVO_DEADZONE = 15
# SERVO_INTERVAL = 0.05
# last_servo_time = 0

# # ================= AUDIO =================
# recognizer = sr.Recognizer()
# is_speaking = False

# # ================= RESPON =================
# BMO_RESPONSES = {
#     "halo": "Halooo! BMO senang bertemu kamu!",
#     "hai": "Haiii! Kamu apa kabar?",
#     "siapa kamu": "BMO adalah robot kecil yang lucu!",
#     "sedih": "Jangan sedih ya, BMO di sini!",
#     "marah": "Ups, jangan marah ya!",
#     "terima kasih": "Sama-sama! BMO senang membantu!",
# }

# # ================= TTS =================
# def resample_audio(audio, orig_sr, target_sr=16000):
#     if orig_sr == target_sr:
#         return audio
#     num_samples = int(len(audio) * target_sr / orig_sr)
#     return np.interp(
#         np.linspace(0, len(audio), num_samples),
#         np.arange(len(audio)),
#         audio.astype(np.float32)
#     ).astype(np.int16)

# def generate_tts(text):
#     try:
#         tmp = os.path.join(tempfile.gettempdir(), "tts.wav")

#         engine = pyttsx3.init()
#         engine.setProperty('rate', 170)
#         engine.save_to_file(text, tmp)
#         engine.runAndWait()

#         with wave.open(tmp, 'rb') as wf:
#             sr_ = wf.getframerate()
#             ch = wf.getnchannels()
#             raw = wf.readframes(wf.getnframes())

#         audio = np.frombuffer(raw, dtype=np.int16)

#         if ch == 2:
#             audio = audio[::2]

#         audio = resample_audio(audio, sr_, 16000)
#         audio = (audio.astype(np.float32) * 0.6).astype(np.int16)

#         os.remove(tmp)
#         return audio.tobytes()

#     except Exception as e:
#         print("TTS Error:", e)
#         return None

# def send_tts(text):
#     global is_speaking
#     is_speaking = True

#     data = generate_tts(text)
#     if data:
#         for i in range(0, len(data), 1400):
#             sock_tts.sendto(data[i:i+1400], (ESP32_IP, ESP32_TTS_PORT))
#             time.sleep(0.04)

#     time.sleep(0.3)
#     is_speaking = False

# def find_response(text):
#     for key in BMO_RESPONSES:
#         if key in text:
#             return BMO_RESPONSES[key]
#     return "BMO mendengar kamu!"

# # ============================================================
# # THREAD 1: CAMERA + FACE + SERVO
# # ============================================================
# def camera_thread():
#     global current_pan, current_tilt, last_servo_time

#     frames = {}

#     while True:
#         data, _ = sock_cam.recvfrom(2048)

#         if len(data) < 5:
#             continue
#         if data[0] != 0xAA or data[1] != 0x55:
#             continue

#         frameID = data[2]
#         totalPackets = data[3]
#         packetIndex = data[4]
#         payload = data[5:]

#         if frameID not in frames:
#             frames[frameID] = [None] * totalPackets

#         frames[frameID][packetIndex] = payload

#         if all(p is not None for p in frames[frameID]):
#             jpg = b''.join(frames[frameID])
#             del frames[frameID]

#             img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
#             if img is None:
#                 continue

#             gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
#             faces = face_cascade.detectMultiScale(gray, 1.3, 5)

#             if len(faces) > 0:
#                 (x, y, w, h) = max(faces, key=lambda f: f[2]*f[3])

#                 cx = x + w//2
#                 cy = y + h//2

#                 offset_x = cx - (CAM_WIDTH // 2)
#                 offset_y = cy - (CAM_HEIGHT // 2)

#                 if abs(offset_x) > SERVO_DEADZONE:
#                     current_pan += -SERVO_STEP if offset_x > 0 else SERVO_STEP

#                 if abs(offset_y) > SERVO_DEADZONE:
#                     current_tilt += -SERVO_STEP if offset_y > 0 else SERVO_STEP

#                 current_pan  = max(0, min(180, current_pan))
#                 current_tilt = max(0, min(180, current_tilt))

#                 cv2.rectangle(img, (x,y), (x+w,y+h), (0,255,0), 2)

#             now = time.time()
#             if now - last_servo_time > SERVO_INTERVAL:
#                 servo_data = bytes([int(current_pan), int(current_tilt)])
#                 sock_servo.sendto(servo_data, (ESP32_IP, SERVO_PORT))
#                 last_servo_time = now

#             cv2.imshow("Robot Cam", img)
#             if cv2.waitKey(1) == 27:
#                 break

# # ============================================================
# # THREAD 2: AUDIO RECEIVER (QUEUE + GAIN)
# # ============================================================
# def audio_receiver():
#     while True:
#         data, _ = sock_audio.recvfrom(2048)

#         if is_speaking:
#             continue

#         pcm = np.frombuffer(data, dtype=np.int16)

#         # 🔥 GAIN (penting)
#         pcm = (pcm.astype(np.float32) * 2.2).clip(-32768, 32767).astype(np.int16)

#         try:
#             audio_queue.put_nowait(pcm)
#         except queue.Full:
#             pass

# # ============================================================
# # THREAD 3: SPEECH RECOGNITION (FIXED BUFFER)
# # ============================================================
# def recognition_worker():
#     recog_buffer = np.array([], dtype=np.int16)

#     print("[SpeechRecognition] READY")

#     while True:
#         try:
#             pcm = audio_queue.get(timeout=1)
#             recog_buffer = np.concatenate((recog_buffer, pcm))

#             # 🔥 buffer 2.5 detik
#             if len(recog_buffer) >= int(SAMPLE_RATE * 2.5):
#                 chunk = recog_buffer[:int(SAMPLE_RATE * 2.5)]
#                 recog_buffer = recog_buffer[int(SAMPLE_RATE * 2.5):]

#                 volume = np.mean(np.abs(chunk))
#                 print("Volume:", volume)

#                 if volume < 400:
#                     continue

#                 audio_data = sr.AudioData(chunk.tobytes(), SAMPLE_RATE, 2)

#                 try:
#                     text = recognizer.recognize_google(
#                         audio_data,
#                         language="id-ID"
#                     )

#                     print("[USER]:", text)

#                     response = find_response(text.lower())
#                     print("[BMO]:", response)

#                     threading.Thread(
#                         target=send_tts,
#                         args=(response,),
#                         daemon=True
#                     ).start()

#                 except sr.UnknownValueError:
#                     print("[STT] Tidak dikenali")
#                 except Exception as e:
#                     print("[STT ERROR]", e)

#         except queue.Empty:
#             continue

# # ================= MAIN =================
# print("SYSTEM STARTED...")

# threading.Thread(target=camera_thread, daemon=True).start()
# threading.Thread(target=audio_receiver, daemon=True).start()
# threading.Thread(target=recognition_worker, daemon=True).start()

# while True:
#     time.sleep(1)










# Versi 4 (Coba servo dibagusin biar posisi pas selalu ke tengah, kamera udah ngikut wajah tapi masih bouncing)
# ================= VERSION FINAL (SERVO FIXED + STABLE TRACKING) =================
import socket
import numpy as np
import cv2
import time
import threading
import speech_recognition as sr
import pyttsx3
import wave
import tempfile
import os
import queue

# ================= CONFIG =================
LOCAL_IP = "0.0.0.0"

CAM_PORT = 5000
AUDIO_PORT = 5005

ESP32_IP = "192.168.137.5"
SERVO_PORT = 6002
ESP32_TTS_PORT = 6001

CAM_WIDTH  = 160
CAM_HEIGHT = 120

SAMPLE_RATE = 16000

# ================= SOCKET =================
sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock_cam.bind((LOCAL_IP, CAM_PORT))

sock_audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock_audio.bind((LOCAL_IP, AUDIO_PORT))

sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock_tts   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# ================= AUDIO QUEUE =================
audio_queue = queue.Queue(maxsize=200)

# ================= FACE =================
face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
)

# ================= SERVO =================
current_pan  = 90
current_tilt = 90

SERVO_STEP = 1
SERVO_DEADZONE = 5
SERVO_INTERVAL = 0.05

last_servo_time = 0

frame_skip = 2
frame_counter = 0

# ================= AUDIO =================
recognizer = sr.Recognizer()
is_speaking = False

# ================= RESPON =================
BMO_RESPONSES = {
    "halo": "Halooo! BMO senang bertemu kamu!",
    "hai": "Haiii! Kamu apa kabar?",
    "siapa kamu": "BMO adalah robot kecil yang lucu!",
    "sedih": "Jangan sedih ya, BMO di sini!",
    "marah": "Ups, jangan marah ya!",
    "terima kasih": "Sama-sama! BMO senang membantu!",
}

# ================= TTS =================
def resample_audio(audio, orig_sr, target_sr=16000):
    if orig_sr == target_sr:
        return audio
    num_samples = int(len(audio) * target_sr / orig_sr)
    return np.interp(
        np.linspace(0, len(audio), num_samples),
        np.arange(len(audio)),
        audio.astype(np.float32)
    ).astype(np.int16)

def generate_tts(text):
    try:
        tmp = os.path.join(tempfile.gettempdir(), "tts.wav")

        engine = pyttsx3.init()
        engine.setProperty('rate', 170)
        engine.save_to_file(text, tmp)
        engine.runAndWait()

        with wave.open(tmp, 'rb') as wf:
            sr_ = wf.getframerate()
            ch = wf.getnchannels()
            raw = wf.readframes(wf.getnframes())

        audio = np.frombuffer(raw, dtype=np.int16)

        if ch == 2:
            audio = audio[::2]

        audio = resample_audio(audio, sr_, 16000)
        audio = (audio.astype(np.float32) * 0.6).astype(np.int16)

        os.remove(tmp)
        return audio.tobytes()

    except Exception as e:
        print("TTS Error:", e)
        return None

def send_tts(text):
    global is_speaking
    is_speaking = True

    data = generate_tts(text)
    if data:
        for i in range(0, len(data), 1400):
            sock_tts.sendto(data[i:i+1400], (ESP32_IP, ESP32_TTS_PORT))
            time.sleep(0.04)

    time.sleep(0.3)
    is_speaking = False

def find_response(text):
    for key in BMO_RESPONSES:
        if key in text:
            return BMO_RESPONSES[key]
    return "BMO mendengar kamu!"

# ============================================================
# THREAD 1: CAMERA + FACE + SERVO (FIXED)
# ============================================================
def camera_thread():
    global current_pan, current_tilt
    global last_servo_time, frame_counter

    frames = {}

    while True:
        data, _ = sock_cam.recvfrom(2048)

        if len(data) < 5:
            continue
        if data[0] != 0xAA or data[1] != 0x55:
            continue

        frameID = data[2]
        totalPackets = data[3]
        packetIndex = data[4]
        payload = data[5:]

        if frameID not in frames:
            frames[frameID] = [None] * totalPackets

        frames[frameID][packetIndex] = payload

        if all(p is not None for p in frames[frameID]):
            jpg = b''.join(frames[frameID])
            del frames[frameID]

            img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue

            frame_counter += 1

            # ===== FRAME SKIP =====
            if frame_counter % frame_skip != 0:
                cv2.imshow("Robot Cam", img)
                if cv2.waitKey(1) == 27:
                    break
                continue

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, 1.2, 6)

            if len(faces) > 0:
                (x, y, w, h) = max(faces, key=lambda f: f[2]*f[3])

                cx = x + w // 2
                cy = y + h // 2

                offset_x = cx - (CAM_WIDTH // 2)
                offset_y = cy - (CAM_HEIGHT // 2)

                # ===== PAN =====
                if abs(offset_x) > SERVO_DEADZONE:
                    if offset_x > 0:
                        current_pan -= SERVO_STEP
                    else:
                        current_pan += SERVO_STEP

                # ===== TILT =====
                if abs(offset_y) > SERVO_DEADZONE:
                    if offset_y > 0:
                        current_tilt -= SERVO_STEP
                    else:
                        current_tilt += SERVO_STEP

                current_pan  = max(0, min(180, current_pan))
                current_tilt = max(0, min(180, current_tilt))

                cv2.rectangle(img, (x,y), (x+w,y+h), (0,255,0), 2)
                cv2.circle(img, (cx, cy), 3, (0,0,255), -1)

            # ===== SEND SERVO (FIX ORDER) =====
            now = time.time()
            if now - last_servo_time > SERVO_INTERVAL:
                servo_data = bytes([int(current_pan), int(current_tilt)])
                # print("SEND:", current_pan, current_tilt)
                sock_servo.sendto(servo_data, (ESP32_IP, SERVO_PORT))
                last_servo_time = now

            cv2.imshow("Robot Cam", img)
            if cv2.waitKey(1) == 27:
                break

# ============================================================
# THREAD 2: AUDIO RECEIVER
# ============================================================
def audio_receiver():
    while True:
        data, _ = sock_audio.recvfrom(2048)

        if is_speaking:
            continue

        pcm = np.frombuffer(data, dtype=np.int16)
        pcm = (pcm.astype(np.float32) * 2.2).clip(-32768, 32767).astype(np.int16)

        try:
            audio_queue.put_nowait(pcm)
        except queue.Full:
            pass

# ============================================================
# THREAD 3: SPEECH RECOGNITION
# ============================================================
def recognition_worker():
    recog_buffer = np.array([], dtype=np.int16)

    print("[SpeechRecognition] READY")

    while True:
        try:
            pcm = audio_queue.get(timeout=1)
            recog_buffer = np.concatenate((recog_buffer, pcm))

            if len(recog_buffer) >= int(SAMPLE_RATE * 2.5):
                chunk = recog_buffer[:int(SAMPLE_RATE * 2.5)]
                recog_buffer = recog_buffer[int(SAMPLE_RATE * 2.5):]

                volume = np.mean(np.abs(chunk))
                print("Volume:", volume)

                if volume < 400:
                    continue

                audio_data = sr.AudioData(chunk.tobytes(), SAMPLE_RATE, 2)

                try:
                    text = recognizer.recognize_google(audio_data, language="id-ID")
                    print("[USER]:", text)

                    response = find_response(text.lower())
                    print("[BMO]:", response)

                    threading.Thread(
                        target=send_tts,
                        args=(response,),
                        daemon=True
                    ).start()

                except sr.UnknownValueError:
                    print("[STT] Tidak dikenali")
                except Exception as e:
                    print("[STT ERROR]", e)

        except queue.Empty:
            continue

# ================= MAIN =================
print("SYSTEM STARTED...")

threading.Thread(target=camera_thread, daemon=True).start()
threading.Thread(target=audio_receiver, daemon=True).start()
threading.Thread(target=recognition_worker, daemon=True).start()

while True:
    time.sleep(1)






# Versi 5 (kamera tidak osilasi)
# ================= ULTRA STABLE FINAL (NO OSCILLATION) =================
# import socket
# import numpy as np
# import cv2
# import time
# import threading
# import speech_recognition as sr
# import pyttsx3
# import wave
# import tempfile
# import os
# import queue

# # ================= CONFIG =================
# LOCAL_IP = "0.0.0.0"

# CAM_PORT = 5000
# AUDIO_PORT = 5005

# ESP32_IP = "192.168.137.5"
# SERVO_PORT = 6002
# ESP32_TTS_PORT = 6001

# CAM_WIDTH  = 160
# CAM_HEIGHT = 120
# SAMPLE_RATE = 16000

# # ================= SOCKET =================
# sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_cam.bind((LOCAL_IP, CAM_PORT))

# sock_audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_audio.bind((LOCAL_IP, AUDIO_PORT))

# sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_tts   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# # ================= AUDIO =================
# audio_queue = queue.Queue(maxsize=200)
# recognizer = sr.Recognizer()
# is_speaking = False

# # ================= FACE =================
# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
# )

# # ================= SERVO =================
# current_pan  = 90.0
# current_tilt = 90.0

# last_sent_pan  = 90
# last_sent_tilt = 90

# SERVO_INTERVAL = 0.08
# SEND_THRESHOLD = 1

# # ================= FILTER =================
# smooth_cx = CAM_WIDTH // 2
# smooth_cy = CAM_HEIGHT // 2
# SMOOTH_FACTOR = 0.85

# # ================= PID =================
# Kp = 0.03
# Kd = 0.06

# prev_error_x = 0
# prev_error_y = 0

# # ================= STABILITY =================
# CENTER_LOCK = 6
# FREEZE_THRESHOLD = 10
# stable_counter = 0
# freeze_mode = False

# # ================= LIMIT =================
# MAX_SPEED = 2.5

# # ================= FRAME =================
# frame_skip = 2
# frame_counter = 0

# # ================= RESPON =================
# BMO_RESPONSES = {
#     "halo": "Halooo! BMO senang bertemu kamu!",
#     "hai": "Haiii! Kamu apa kabar?",
#     "siapa kamu": "BMO adalah robot kecil yang lucu!",
#     "sedih": "Jangan sedih ya, BMO di sini!",
#     "marah": "Ups, jangan marah ya!",
#     "terima kasih": "Sama-sama! BMO senang membantu!",
# }

# # ================= TTS =================
# def resample_audio(audio, orig_sr, target_sr=16000):
#     if orig_sr == target_sr:
#         return audio
#     num_samples = int(len(audio) * target_sr / orig_sr)
#     return np.interp(
#         np.linspace(0, len(audio), num_samples),
#         np.arange(len(audio)),
#         audio.astype(np.float32)
#     ).astype(np.int16)

# def generate_tts(text):
#     try:
#         tmp = os.path.join(tempfile.gettempdir(), "tts.wav")
#         engine = pyttsx3.init()
#         engine.setProperty('rate', 170)
#         engine.save_to_file(text, tmp)
#         engine.runAndWait()

#         with wave.open(tmp, 'rb') as wf:
#             sr_ = wf.getframerate()
#             raw = wf.readframes(wf.getnframes())

#         audio = np.frombuffer(raw, dtype=np.int16)
#         audio = resample_audio(audio, sr_, 16000)

#         os.remove(tmp)
#         return audio.tobytes()

#     except Exception as e:
#         print("TTS Error:", e)
#         return None

# def send_tts(text):
#     global is_speaking
#     is_speaking = True

#     data = generate_tts(text)
#     if data:
#         for i in range(0, len(data), 1400):
#             sock_tts.sendto(data[i:i+1400], (ESP32_IP, ESP32_TTS_PORT))
#             time.sleep(0.04)

#     time.sleep(0.3)
#     is_speaking = False

# def find_response(text):
#     for key in BMO_RESPONSES:
#         if key in text:
#             return BMO_RESPONSES[key]
#     return "BMO mendengar kamu!"

# # ============================================================
# # CAMERA + SERVO THREAD (FINAL FIX)
# # ============================================================
# def camera_thread():
#     global current_pan, current_tilt
#     global prev_error_x, prev_error_y
#     global smooth_cx, smooth_cy
#     global stable_counter, freeze_mode
#     global last_sent_pan, last_sent_tilt
#     global frame_counter

#     frames = {}
#     last_servo_time = 0

#     while True:
#         data, _ = sock_cam.recvfrom(2048)

#         if len(data) < 5:
#             continue
#         if data[0] != 0xAA or data[1] != 0x55:
#             continue

#         frameID = data[2]
#         totalPackets = data[3]
#         packetIndex = data[4]
#         payload = data[5:]

#         if frameID not in frames:
#             frames[frameID] = [None] * totalPackets

#         frames[frameID][packetIndex] = payload

#         if all(p is not None for p in frames[frameID]):
#             jpg = b''.join(frames[frameID])
#             del frames[frameID]

#             img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
#             if img is None:
#                 continue

#             frame_counter += 1
#             if frame_counter % frame_skip != 0:
#                 cv2.imshow("Robot Cam", img)
#                 if cv2.waitKey(1) == 27:
#                     break
#                 continue

#             gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
#             faces = face_cascade.detectMultiScale(gray, 1.2, 6)

#             if len(faces) > 0:
#                 (x, y, w, h) = max(faces, key=lambda f: f[2]*f[3])

#                 cx_raw = x + w // 2
#                 cy_raw = y + h // 2

#                 # ===== SMOOTHING =====
#                 smooth_cx = int(SMOOTH_FACTOR * smooth_cx + (1 - SMOOTH_FACTOR) * cx_raw)
#                 smooth_cy = int(SMOOTH_FACTOR * smooth_cy + (1 - SMOOTH_FACTOR) * cy_raw)

#                 error_x = smooth_cx - (CAM_WIDTH // 2)
#                 error_y = smooth_cy - (CAM_HEIGHT // 2)

#                 # ===== STABILITY =====
#                 if abs(error_x) < CENTER_LOCK and abs(error_y) < CENTER_LOCK:
#                     stable_counter += 1
#                 else:
#                     stable_counter = 0

#                 freeze_mode = stable_counter > FREEZE_THRESHOLD

#                 # ===== CONTROL =====
#                 if not freeze_mode:
#                     d_error_x = error_x - prev_error_x
#                     d_error_y = error_y - prev_error_y

#                     output_x = Kp * error_x + Kd * d_error_x
#                     output_y = Kp * error_y + Kd * d_error_y

#                     output_x = max(-MAX_SPEED, min(MAX_SPEED, output_x))
#                     output_y = max(-MAX_SPEED, min(MAX_SPEED, output_y))

#                     current_pan  -= output_x
#                     current_tilt -= output_y

#                     current_pan  = max(0, min(180, current_pan))
#                     current_tilt = max(0, min(180, current_tilt))

#                     prev_error_x = error_x
#                     prev_error_y = error_y

#                 cv2.rectangle(img, (x,y), (x+w,y+h), (0,255,0), 2)
#                 cv2.circle(img, (smooth_cx, smooth_cy), 3, (0,0,255), -1)

#             # ===== SEND SERVO =====
#             now = time.time()
#             if now - last_servo_time > SERVO_INTERVAL:

#                 pan_int  = int(current_pan)
#                 tilt_int = int(current_tilt)

#                 if not freeze_mode:
#                     if (abs(pan_int - last_sent_pan) >= SEND_THRESHOLD or
#                         abs(tilt_int - last_sent_tilt) >= SEND_THRESHOLD):

#                         sock_servo.sendto(
#                             bytes([pan_int, tilt_int]),
#                             (ESP32_IP, SERVO_PORT)
#                         )

#                         last_sent_pan  = pan_int
#                         last_sent_tilt = tilt_int

#                 last_servo_time = now

#             cv2.imshow("Robot Cam", img)
#             if cv2.waitKey(1) == 27:
#                 break

# # ============================================================
# # THREAD 2: AUDIO RECEIVER
# # ============================================================
# def audio_receiver():
#     while True:
#         data, _ = sock_audio.recvfrom(2048)

#         if is_speaking:
#             continue

#         pcm = np.frombuffer(data, dtype=np.int16)
#         pcm = (pcm.astype(np.float32) * 2.2).clip(-32768, 32767).astype(np.int16)

#         try:
#             audio_queue.put_nowait(pcm)
#         except queue.Full:
#             pass

# # ============================================================
# # THREAD 3: SPEECH RECOGNITION
# # ============================================================
# def recognition_worker():
#     recog_buffer = np.array([], dtype=np.int16)

#     print("[SpeechRecognition] READY")

#     while True:
#         try:
#             pcm = audio_queue.get(timeout=1)
#             recog_buffer = np.concatenate((recog_buffer, pcm))

#             if len(recog_buffer) >= int(SAMPLE_RATE * 2.5):
#                 chunk = recog_buffer[:int(SAMPLE_RATE * 2.5)]
#                 recog_buffer = recog_buffer[int(SAMPLE_RATE * 2.5):]

#                 volume = np.mean(np.abs(chunk))
#                 print("Volume:", volume)

#                 if volume < 400:
#                     continue

#                 audio_data = sr.AudioData(chunk.tobytes(), SAMPLE_RATE, 2)

#                 try:
#                     text = recognizer.recognize_google(audio_data, language="id-ID")
#                     print("[USER]:", text)

#                     response = find_response(text.lower())
#                     print("[BMO]:", response)

#                     threading.Thread(
#                         target=send_tts,
#                         args=(response,),
#                         daemon=True
#                     ).start()

#                 except sr.UnknownValueError:
#                     print("[STT] Tidak dikenali")
#                 except Exception as e:
#                     print("[STT ERROR]", e)

#         except queue.Empty:
#             continue

# # ================= MAIN =================
# print("SYSTEM STARTED...")

# threading.Thread(target=camera_thread, daemon=True).start()
# threading.Thread(target=audio_receiver, daemon=True).start()
# threading.Thread(target=recognition_worker, daemon=True).start()

# while True:
#     time.sleep(1)







# Versi 6 servo ga pakai i2c lagi
# ================= FINAL STABLE VERSION =================
# import socket
# import numpy as np
# import cv2
# import time
# import threading
# import queue

# LOCAL_IP = "0.0.0.0"

# CAM_PORT = 5000
# ESP32_IP = "192.168.137.5"
# SERVO_PORT = 6002

# sock_cam = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
# sock_cam.bind((LOCAL_IP, CAM_PORT))

# sock_servo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
# )

# current_pan = 90
# current_tilt = 90

# SERVO_INTERVAL = 0.12
# SEND_THRESHOLD = 2

# frames = {}
# frames_time = {}

# def camera_thread():
#     global current_pan, current_tilt

#     last_servo_time = 0

#     while True:
#         data, _ = sock_cam.recvfrom(2048)

#         if len(data) < 7:
#             continue
#         if data[0] != 0xAA or data[1] != 0x55:
#             continue

#         frameID = data[2]
#         totalPackets = int.from_bytes(data[3:5], 'little')
#         packetIndex  = int.from_bytes(data[5:7], 'little')
#         payload = data[7:]

#         if frameID not in frames:
#             frames[frameID] = [None] * totalPackets
#             frames_time[frameID] = time.time()

#         frames[frameID][packetIndex] = payload

#         # cleanup
#         for fid in list(frames.keys()):
#             if time.time() - frames_time[fid] > 0.5:
#                 del frames[fid]
#                 del frames_time[fid]

#         if all(p is not None for p in frames[frameID]):
#             jpg = b''.join(frames[frameID])
#             del frames[frameID]
#             del frames_time[frameID]

#             img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
#             if img is None:
#                 continue

#             gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
#             faces = face_cascade.detectMultiScale(gray, 1.3, 5)

#             if len(faces) > 0:
#                 (x, y, w, h) = faces[0]

#                 cx = x + w//2
#                 cy = y + h//2

#                 error_x = cx - img.shape[1]//2
#                 error_y = cy - img.shape[0]//2

#                 current_pan -= error_x * 0.02
#                 current_tilt -= error_y * 0.02

#                 current_pan = max(0, min(180, current_pan))
#                 current_tilt = max(0, min(180, current_tilt))

#                 cv2.rectangle(img,(x,y),(x+w,y+h),(0,255,0),2)

#             # send servo
#             if time.time() - last_servo_time > SERVO_INTERVAL:
#                 pan = int(current_pan)
#                 tilt = int(current_tilt)

#                 sock_servo.sendto(
#                     bytes([pan, tilt]),
#                     (ESP32_IP, SERVO_PORT)
#                 )

#                 last_servo_time = time.time()

#             cv2.imshow("Robot Cam", img)
#             if cv2.waitKey(1) == 27:
#                 break


# print("SYSTEM START")
# threading.Thread(target=camera_thread, daemon=True).start()

# while True:
#     time.sleep(1)