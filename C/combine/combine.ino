// Versi 1 [Stabil] x  Versi 4 combine.py
// ============================================================
// FINAL INTEGRATED SYSTEM (ESP32-S3)
// Camera + Servo + Audio (Mic + Speaker) + UDP
// FIX: Separate I2C bus (Audio vs Servo)
// ============================================================

#include "esp_camera.h"
#include "img_converters.h"
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

// AUDIO
#include "AudioTools.h"
#include "AudioTools/AudioLibs/AudioBoardStream.h"
#include "ESP32S3AISmartSpeaker.h"

using namespace audio_tools;
using namespace audio_driver;

// ================= WIFI =================
const char *ssid = "TUF_F15";
const char *password = "12345678";

IPAddress serverIP(192,168,137,1);

// ================= PORT =================
const uint16_t CAM_PORT   = 5000;
const uint16_t SERVO_PORT = 6002;
const uint16_t AUDIO_PORT = 5005;
const uint16_t TTS_PORT   = 6001;

// ================= UDP =================
WiFiUDP udp_cam;
WiFiUDP udp_servo;
WiFiUDP udp_audio;
WiFiUDP udp_tts;

// ================= CAMERA =================
#define CAM_PIN_PWDN -1
#define CAM_PIN_RESET -1
#define CAM_PIN_XCLK 43
#define CAM_PIN_SIOD 11
#define CAM_PIN_SIOC 10
#define CAM_PIN_D7 48
#define CAM_PIN_D6 47
#define CAM_PIN_D5 46
#define CAM_PIN_D4 45
#define CAM_PIN_D3 39
#define CAM_PIN_D2 18
#define CAM_PIN_D1 17
#define CAM_PIN_D0 2
#define CAM_PIN_VSYNC 21
#define CAM_PIN_HREF 1
#define CAM_PIN_PCLK 44

#define UDP_CHUNK 1200
uint8_t frameID = 0;

// ================= SERVO (I2C TERPISAH) =================
#define SDA_PIN 5
#define SCL_PIN 6

TwoWire I2C_Servo = TwoWire(1);   // <-- FIX utama

Adafruit_PWMServoDriver pca9685 = Adafruit_PWMServoDriver(0x40, I2C_Servo);

#define SERVOMIN 150
#define SERVOMAX 600

uint16_t angleToPulse(int angle) {
  return map(angle, 0, 180, SERVOMIN, SERVOMAX);
}

void setServo(uint8_t ch, int angle) {
  angle = constrain(angle, 0, 180);
  pca9685.setPWM(ch, 0, angleToPulse(angle));
}

// ================= AUDIO =================
AudioInfo info(16000, 1, 16);
AudioBoardStream audio(ESP32S3AISmartSpeaker);

#define FRAME_SAMPLES 320
#define FRAME_BYTES (FRAME_SAMPLES * 2)

uint8_t frame[FRAME_BYTES];
uint16_t mic_got = 0;
uint8_t tts_buf[1400];

// ================= WIFI =================
void wifi_connect() {
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }
  Serial.println(WiFi.localIP());
}

// ================= CAMERA INIT =================
bool camera_init() {
  camera_config_t config;

  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;

  config.pin_d0 = CAM_PIN_D0;
  config.pin_d1 = CAM_PIN_D1;
  config.pin_d2 = CAM_PIN_D2;
  config.pin_d3 = CAM_PIN_D3;
  config.pin_d4 = CAM_PIN_D4;
  config.pin_d5 = CAM_PIN_D5;
  config.pin_d6 = CAM_PIN_D6;
  config.pin_d7 = CAM_PIN_D7;

  config.pin_xclk = CAM_PIN_XCLK;
  config.pin_pclk = CAM_PIN_PCLK;
  config.pin_vsync = CAM_PIN_VSYNC;
  config.pin_href = CAM_PIN_HREF;

  config.pin_sccb_sda = CAM_PIN_SIOD;
  config.pin_sccb_scl = CAM_PIN_SIOC;

  config.pin_pwdn = CAM_PIN_PWDN;
  config.pin_reset = CAM_PIN_RESET;

  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_RGB565;

  config.frame_size = FRAMESIZE_QQVGA;
  config.fb_count = 1;
  config.fb_location = CAMERA_FB_IN_PSRAM;

  return esp_camera_init(&config) == ESP_OK;
}

// ================= SETUP =================
void setup() {
  Serial.begin(115200);

  wifi_connect();

  udp_cam.begin(0);
  udp_servo.begin(SERVO_PORT);
  udp_audio.begin(0);
  udp_tts.begin(TTS_PORT);

  camera_init();

  // ===== I2C SERVO (Wire1) =====
  I2C_Servo.begin(SDA_PIN, SCL_PIN);
  pca9685.begin();
  pca9685.setPWMFreq(50);

  setServo(0, 90);
  setServo(1, 90);

  // ===== AUDIO INIT (pakai Wire default, JANGAN DIUBAH) =====
  auto cfg = audio.defaultConfig(RXTX_MODE);
  cfg.copyFrom(info);

  if (!audio.begin(cfg)) {
    Serial.println("Audio FAIL");
    while (1);
  }

  audio.setVolume(0.4);

  Serial.println("SYSTEM READY");
}

// ================= LOOP =================
void loop() {

  // ===== CAMERA STREAM =====
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb) {
    uint8_t *jpg_buf = NULL;
    size_t jpg_len = 0;

    if (frame2jpg(fb, 50, &jpg_buf, &jpg_len)) {
      uint16_t totalPackets = (jpg_len + UDP_CHUNK - 1) / UDP_CHUNK;

      for (uint16_t i = 0; i < totalPackets; i++) {
        uint32_t offset = i * UDP_CHUNK;
        uint16_t size = min((uint32_t)UDP_CHUNK, jpg_len - offset);

        udp_cam.beginPacket(serverIP, CAM_PORT);
        udp_cam.write(0xAA);
        udp_cam.write(0x55);
        udp_cam.write(frameID);
        udp_cam.write(totalPackets);
        udp_cam.write(i);
        udp_cam.write(jpg_buf + offset, size);
        udp_cam.endPacket();
      }

      frameID++;
      free(jpg_buf);
    }
    esp_camera_fb_return(fb);
  }

  // ===== SERVO CONTROL =====
  // int packetSize = udp_servo.parsePacket();
  // if (packetSize >= 2) {
  //   uint8_t buf[2];
  //   udp_servo.read(buf, 2);
  //   setServo(0, buf[1]);
  //   setServo(1, buf[0]);
  // }
  int packetSize = udp_servo.parsePacket();
  if (packetSize >= 2) {
    uint8_t buf[2];
    udp_servo.read(buf, 2);

    Serial.printf("RECV: %d %d\n", buf[0], buf[1]);

    setServo(0, buf[1]);
    setServo(1, buf[0]);
  }

  // ===== MIC STREAM =====
  if (audio.available()) {
    int r = audio.readBytes(frame + mic_got, FRAME_BYTES - mic_got);
    if (r > 0) mic_got += r;
  }

  if (mic_got >= FRAME_BYTES) {
    int16_t *samples = (int16_t*)frame;

    for (int i = 0; i < FRAME_SAMPLES; i++) {
      int32_t s = samples[i] * 5;
      if (s > 32767) s = 32767;
      if (s < -32768) s = -32768;
      samples[i] = (int16_t)s;
    }

    udp_audio.beginPacket(serverIP, AUDIO_PORT);
    udp_audio.write(frame, FRAME_BYTES);
    udp_audio.endPacket();

    mic_got = 0;
  }

  // ===== TTS PLAYBACK =====
  int ttsSize = udp_tts.parsePacket();
  if (ttsSize > 0) {
    int len = udp_tts.read(tts_buf, sizeof(tts_buf));
    if (len > 0) {
      audio.write(tts_buf, len);
    }
  }
}










// Versi 2 REVISI SERVO NON-I2C [FAILED]
// ============================================================
// FINAL INTEGRATED SYSTEM (ESP32-S3)
// Camera + Servo + Audio (Mic + Speaker) + UDP
// FIX: Servo langsung PWM (NO I2C)
// ============================================================

// #include "esp_camera.h"
// #include "img_converters.h"
// #include <Arduino.h>
// #include <WiFi.h>
// #include <WiFiUdp.h>

// // ================= SERVO (DIRECT PWM) =================
// #include <ESP32Servo.h>

// Servo servoX;
// Servo servoY;

// #define SERVO_PIN_X 5
// #define SERVO_PIN_Y 6

// void setServo(uint8_t ch, int angle) {
//   angle = constrain(angle, 0, 180);

//   if (ch == 0) {
//     servoX.write(angle);
//   } else if (ch == 1) {
//     servoY.write(angle);
//   }
// }

// // ================= AUDIO =================
// #include "AudioTools.h"
// #include "AudioTools/AudioLibs/AudioBoardStream.h"
// #include "ESP32S3AISmartSpeaker.h"

// using namespace audio_tools;
// using namespace audio_driver;

// // ================= WIFI =================
// const char *ssid = "TUF_F15";
// const char *password = "12345678";

// IPAddress serverIP(192,168,137,1);

// // ================= PORT =================
// const uint16_t CAM_PORT   = 5000;
// const uint16_t SERVO_PORT = 6002;
// const uint16_t AUDIO_PORT = 5005;
// const uint16_t TTS_PORT   = 6001;

// // ================= UDP =================
// WiFiUDP udp_cam;
// WiFiUDP udp_servo;
// WiFiUDP udp_audio;
// WiFiUDP udp_tts;

// // ================= CAMERA =================
// #define CAM_PIN_PWDN -1
// #define CAM_PIN_RESET -1
// #define CAM_PIN_XCLK 43
// #define CAM_PIN_SIOD 11
// #define CAM_PIN_SIOC 10
// #define CAM_PIN_D7 48
// #define CAM_PIN_D6 47
// #define CAM_PIN_D5 46
// #define CAM_PIN_D4 45
// #define CAM_PIN_D3 39
// #define CAM_PIN_D2 18
// #define CAM_PIN_D1 17
// #define CAM_PIN_D0 2
// #define CAM_PIN_VSYNC 21
// #define CAM_PIN_HREF 1
// #define CAM_PIN_PCLK 44

// #define UDP_CHUNK 1200
// uint8_t frameID = 0;

// // ================= AUDIO =================
// AudioInfo info(16000, 1, 16);
// AudioBoardStream audio(ESP32S3AISmartSpeaker);

// #define FRAME_SAMPLES 320
// #define FRAME_BYTES (FRAME_SAMPLES * 2)

// uint8_t frame[FRAME_BYTES];
// uint16_t mic_got = 0;
// uint8_t tts_buf[1400];

// // ================= WIFI =================
// void wifi_connect() {
//   WiFi.begin(ssid, password);
//   while (WiFi.status() != WL_CONNECTED) {
//     delay(300);
//   }
//   Serial.println(WiFi.localIP());
// }

// // ================= CAMERA INIT =================
// bool camera_init() {
//   camera_config_t config;

//   config.ledc_channel = LEDC_CHANNEL_0;
//   config.ledc_timer   = LEDC_TIMER_0;

//   config.pin_d0 = CAM_PIN_D0;
//   config.pin_d1 = CAM_PIN_D1;
//   config.pin_d2 = CAM_PIN_D2;
//   config.pin_d3 = CAM_PIN_D3;
//   config.pin_d4 = CAM_PIN_D4;
//   config.pin_d5 = CAM_PIN_D5;
//   config.pin_d6 = CAM_PIN_D6;
//   config.pin_d7 = CAM_PIN_D7;

//   config.pin_xclk = CAM_PIN_XCLK;
//   config.pin_pclk = CAM_PIN_PCLK;
//   config.pin_vsync = CAM_PIN_VSYNC;
//   config.pin_href = CAM_PIN_HREF;

//   config.pin_sccb_sda = CAM_PIN_SIOD;
//   config.pin_sccb_scl = CAM_PIN_SIOC;

//   config.pin_pwdn = CAM_PIN_PWDN;
//   config.pin_reset = CAM_PIN_RESET;

//   config.xclk_freq_hz = 20000000;
//   config.pixel_format = PIXFORMAT_RGB565;

//   config.frame_size = FRAMESIZE_QQVGA;
//   config.fb_count = 1;
//   config.fb_location = CAMERA_FB_IN_PSRAM;

//   return esp_camera_init(&config) == ESP_OK;
// }

// // ================= SETUP =================
// void setup() {
//   Serial.begin(115200);

//   wifi_connect();

//   udp_cam.begin(0);
//   udp_servo.begin(SERVO_PORT);
//   udp_audio.begin(0);
//   udp_tts.begin(TTS_PORT);

//   camera_init();

//   // ===== SERVO DIRECT PWM =====
//   servoX.setPeriodHertz(50);
//   servoY.setPeriodHertz(50);

//   servoX.attach(SERVO_PIN_X, 500, 2400);
//   servoY.attach(SERVO_PIN_Y, 500, 2400);

//   servoX.write(90);
//   servoY.write(90);

//   // ===== AUDIO INIT =====
//   auto cfg = audio.defaultConfig(RXTX_MODE);
//   cfg.copyFrom(info);

//   if (!audio.begin(cfg)) {
//     Serial.println("Audio FAIL");
//     while (1);
//   }

//   audio.setVolume(0.4);

//   Serial.println("SYSTEM READY");
// }

// // ================= LOOP =================
// void loop() {

//   // ===== CAMERA STREAM =====
//   camera_fb_t *fb = esp_camera_fb_get();
//   if (fb) {
//     uint8_t *jpg_buf = NULL;
//     size_t jpg_len = 0;

//     if (frame2jpg(fb, 50, &jpg_buf, &jpg_len)) {
//       uint16_t totalPackets = (jpg_len + UDP_CHUNK - 1) / UDP_CHUNK;

//       for (uint16_t i = 0; i < totalPackets; i++) {
//         uint32_t offset = i * UDP_CHUNK;
//         uint16_t size = min((uint32_t)UDP_CHUNK, jpg_len - offset);

//         udp_cam.beginPacket(serverIP, CAM_PORT);
//         udp_cam.write(0xAA);
//         udp_cam.write(0x55);
//         udp_cam.write(frameID);
//         udp_cam.write(totalPackets);
//         udp_cam.write(i);
//         udp_cam.write(jpg_buf + offset, size);
//         udp_cam.endPacket();
//       }

//       frameID++;
//       free(jpg_buf);
//     }
//     esp_camera_fb_return(fb);
//   }

//   // ===== SERVO CONTROL =====
//   int packetSize = udp_servo.parsePacket();
//   if (packetSize >= 2) {
//     uint8_t buf[2];
//     udp_servo.read(buf, 2);

//     Serial.printf("RECV: %d %d\n", buf[0], buf[1]);

//     setServo(0, buf[1]);
//     setServo(1, buf[0]);
//   }

//   // ===== MIC STREAM =====
//   if (audio.available()) {
//     int r = audio.readBytes(frame + mic_got, FRAME_BYTES - mic_got);
//     if (r > 0) mic_got += r;
//   }

//   if (mic_got >= FRAME_BYTES) {
//     int16_t *samples = (int16_t*)frame;

//     for (int i = 0; i < FRAME_SAMPLES; i++) {
//       int32_t s = samples[i] * 5;
//       if (s > 32767) s = 32767;
//       if (s < -32768) s = -32768;
//       samples[i] = (int16_t)s;
//     }

//     udp_audio.beginPacket(serverIP, AUDIO_PORT);
//     udp_audio.write(frame, FRAME_BYTES);
//     udp_audio.endPacket();

//     mic_got = 0;
//   }

//   // ===== TTS PLAYBACK =====
//   int ttsSize = udp_tts.parsePacket();
//   if (ttsSize > 0) {
//     int len = udp_tts.read(tts_buf, sizeof(tts_buf));
//     if (len > 0) {
//       audio.write(tts_buf, len);
//     }
//   }
// }





// Versi 3 (versi 2 direvisi dicoba lagi)
// ============================================================
// FINAL STABLE SYSTEM (ESP32-S3)
// Camera + Servo + Audio + UDP (FIXED)
// ============================================================

// #include "esp_camera.h"
// #include <Arduino.h>
// #include <WiFi.h>
// #include <WiFiUdp.h>
// #include <ESP32Servo.h>

// // ================= SERVO =================
// Servo servoX;
// Servo servoY;

// #define SERVO_PIN_X 5
// #define SERVO_PIN_Y 6

// void setServo(uint8_t ch, int angle) {
//   angle = constrain(angle, 0, 180);

//   if (ch == 0) servoX.write(angle);
//   else if (ch == 1) servoY.write(angle);
// }

// // ================= AUDIO =================
// #include "AudioTools.h"
// #include "AudioTools/AudioLibs/AudioBoardStream.h"
// #include "ESP32S3AISmartSpeaker.h"

// using namespace audio_tools;
// using namespace audio_driver;

// // ================= WIFI =================
// const char *ssid = "TUF_F15";
// const char *password = "12345678";

// IPAddress serverIP(192,168,137,1);

// // ================= PORT =================
// const uint16_t CAM_PORT   = 5000;
// const uint16_t SERVO_PORT = 6002;
// const uint16_t AUDIO_PORT = 5005;
// const uint16_t TTS_PORT   = 6001;

// // ================= UDP =================
// WiFiUDP udp_cam;
// WiFiUDP udp_servo;
// WiFiUDP udp_audio;
// WiFiUDP udp_tts;

// // ================= CAMERA =================
// #define CAM_PIN_PWDN -1
// #define CAM_PIN_RESET -1
// #define CAM_PIN_XCLK 43
// #define CAM_PIN_SIOD 11
// #define CAM_PIN_SIOC 10
// #define CAM_PIN_D7 48
// #define CAM_PIN_D6 47
// #define CAM_PIN_D5 46
// #define CAM_PIN_D4 45
// #define CAM_PIN_D3 39
// #define CAM_PIN_D2 18
// #define CAM_PIN_D1 17
// #define CAM_PIN_D0 2
// #define CAM_PIN_VSYNC 21
// #define CAM_PIN_HREF 1
// #define CAM_PIN_PCLK 44

// #define UDP_CHUNK 1200
// uint8_t frameID = 0;

// // ================= AUDIO =================
// AudioInfo info(16000, 1, 16);
// AudioBoardStream audio(ESP32S3AISmartSpeaker);

// #define FRAME_SAMPLES 320
// #define FRAME_BYTES (FRAME_SAMPLES * 2)

// uint8_t frame[FRAME_BYTES];
// uint16_t mic_got = 0;
// uint8_t tts_buf[1400];

// // ================= WIFI =================
// void wifi_connect() {
//   WiFi.begin(ssid, password);
//   while (WiFi.status() != WL_CONNECTED) delay(300);
//   Serial.println(WiFi.localIP());
// }

// // ================= CAMERA INIT =================
// bool camera_init() {
//   camera_config_t config;

//   config.ledc_channel = LEDC_CHANNEL_0;
//   config.ledc_timer   = LEDC_TIMER_0;

//   config.pin_d0 = CAM_PIN_D0;
//   config.pin_d1 = CAM_PIN_D1;
//   config.pin_d2 = CAM_PIN_D2;
//   config.pin_d3 = CAM_PIN_D3;
//   config.pin_d4 = CAM_PIN_D4;
//   config.pin_d5 = CAM_PIN_D5;
//   config.pin_d6 = CAM_PIN_D6;
//   config.pin_d7 = CAM_PIN_D7;

//   config.pin_xclk = CAM_PIN_XCLK;
//   config.pin_pclk = CAM_PIN_PCLK;
//   config.pin_vsync = CAM_PIN_VSYNC;
//   config.pin_href = CAM_PIN_HREF;

//   config.pin_sccb_sda = CAM_PIN_SIOD;
//   config.pin_sccb_scl = CAM_PIN_SIOC;

//   config.pin_pwdn = CAM_PIN_PWDN;
//   config.pin_reset = CAM_PIN_RESET;

//   config.xclk_freq_hz = 20000000;
//   config.pixel_format = PIXFORMAT_JPEG; // FIX

//   config.frame_size = FRAMESIZE_QQVGA;
//   config.fb_count = 1;
//   config.fb_location = CAMERA_FB_IN_PSRAM;

//   return esp_camera_init(&config) == ESP_OK;
// }

// // ================= SETUP =================
// void setup() {
//   Serial.begin(115200);

//   wifi_connect();

//   udp_cam.begin(0);
//   udp_servo.begin(SERVO_PORT);
//   udp_audio.begin(0);
//   udp_tts.begin(TTS_PORT);

//   camera_init();

//   servoX.setPeriodHertz(50);
//   servoY.setPeriodHertz(50);

//   servoX.attach(SERVO_PIN_X, 500, 2400);
//   servoY.attach(SERVO_PIN_Y, 500, 2400);

//   servoX.write(90);
//   servoY.write(90);

//   auto cfg = audio.defaultConfig(RXTX_MODE);
//   cfg.copyFrom(info);

//   if (!audio.begin(cfg)) {
//     Serial.println("Audio FAIL");
//     while (1);
//   }

//   audio.setVolume(0.4);

//   Serial.println("SYSTEM READY");
// }

// // ================= LOOP =================
// void loop() {

//   // ===== CAMERA STREAM =====
//   camera_fb_t *fb = esp_camera_fb_get();
//   if (fb) {

//     uint8_t *jpg_buf = fb->buf;
//     size_t jpg_len = fb->len;

//     uint16_t totalPackets = (jpg_len + UDP_CHUNK - 1) / UDP_CHUNK;

//     for (uint16_t i = 0; i < totalPackets; i++) {
//       uint32_t offset = i * UDP_CHUNK;
//       uint16_t size = min((uint32_t)UDP_CHUNK, jpg_len - offset);

//       udp_cam.beginPacket(serverIP, CAM_PORT);
//       udp_cam.write(0xAA);
//       udp_cam.write(0x55);
//       udp_cam.write(frameID);
//       udp_cam.write((uint8_t*)&totalPackets, 2); // FIX
//       udp_cam.write((uint8_t*)&i, 2);            // FIX
//       udp_cam.write(jpg_buf + offset, size);
//       udp_cam.endPacket();
//     }

//     frameID++;
//     esp_camera_fb_return(fb);
//   }

//   // ===== SERVO CONTROL =====
//   int packetSize = udp_servo.parsePacket();
//   if (packetSize >= 2) {
//     uint8_t buf[2];
//     udp_servo.read(buf, 2);

//     setServo(0, buf[0]); // FIX
//     setServo(1, buf[1]); // FIX
//   }

//   // ===== MIC STREAM =====
//   if (audio.available()) {
//     int r = audio.readBytes(frame + mic_got, FRAME_BYTES - mic_got);
//     if (r > 0) mic_got += r;
//   }

//   if (mic_got >= FRAME_BYTES) {
//     udp_audio.beginPacket(serverIP, AUDIO_PORT);
//     udp_audio.write(frame, FRAME_BYTES);
//     udp_audio.endPacket();
//     mic_got = 0;
//   }

//   // ===== TTS =====
//   int ttsSize = udp_tts.parsePacket();
//   if (ttsSize > 0) {
//     int len = udp_tts.read(tts_buf, sizeof(tts_buf));
//     if (len > 0) audio.write(tts_buf, len);
//   }
// }





















// Tes servo
// #include <ESP32Servo.h>

// Servo myservo;

// int angle = 90;

// void setup() {
//   Serial.begin(9600);

//   myservo.attach(5);  // pin PWM ESP32
//   myservo.write(angle);

//   Serial.println("Masukkan sudut (0-180):");
// }

// void loop() {
//   if (Serial.available() > 0) {
//     int input = Serial.parseInt();

//     if (input >= 0 && input <= 180) {
//       angle = input;
//       myservo.write(angle);

//       Serial.print("Servo ke: ");
//       Serial.println(angle);
//     } else {
//       Serial.println("Input harus 0 - 180");
//     }

//     while (Serial.available() > 0) {
//       Serial.read();
//     }
//   }
// }
