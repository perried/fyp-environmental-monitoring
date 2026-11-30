#include <SPI.h>
#include "Config.h"
#include "Mq2.h"

namespace {

// =====================================================
// MCP3008 SPI CONNECTIONS
// =====================================================

#define MCP_CS   Config::mcpCsPin
#define SPI_SCK  Config::spiSckPin
#define SPI_MISO Config::spiMisoPin
#define SPI_MOSI Config::spiMosiPin

#define MQ1_CHANNEL 0


// =====================================================
// CIRCUIT PARAMETERS
// =====================================================

const float VREF = 3.30;     // MCP3008 reference voltage
const float VC   = 5.00;     // MQ-2 supply voltage

// Actual MQ-2 load resistor
const float RL = 1.0;        // kOhm


// Voltage divider:
//
// MQ2 AO ---- 10k ----+---- MCP3008
//                     |
//                    20k
//                     |
//                    GND
//
const float R_TOP    = 10.0;
const float R_BOTTOM = 20.0;

const float DIVIDER_GAIN =
  (R_TOP + R_BOTTOM) / R_BOTTOM;


// =====================================================
// CALIBRATION
// =====================================================

const float CLEAN_AIR_FACTOR = 9.83;

// Clean-air Rs values selected from testing
const float RS1_CLEAN = 60.4;   // kOhm

// Individual sensor Ro
const float Ro1 =
  RS1_CLEAN / CLEAN_AIR_FACTOR;

// =====================================================
// GAS DETECTION SETTINGS
// =====================================================

// PROVISIONAL threshold.
//
// Lower Rs/Ro means stronger MQ-2 response.
//
// Clean air should normally be higher.
// Current threshold is only for prototype testing.
const float GAS_THRESHOLD = 4.0;


// Hysteresis:
//
// Sensor detects below 4.0
// but must recover above 4.5 before clearing.
//
// This stops:
// 3.99 -> begin confirmation
// 4.01 -> remain in alarm
// 4.51 -> begin clearing
// etc.
//
const float GAS_CLEAR_THRESHOLD = 4.5;


// Sensor must remain below threshold for this long
// before being considered to detect gas.
const unsigned long GAS_CONFIRM_TIME = 3000;


// Sensor must remain above clear threshold before
// gas condition is cleared.
const unsigned long GAS_CLEAR_TIME = 3000;


// =====================================================
// FAULT DETECTION SETTINGS
// =====================================================

// MCP3008 reading near zero means sensor is probably:
//
// - disconnected
// - unpowered
// - broken wire
//
// During testing we observed disconnected ≈ 0.
const float RAW_FAULT_THRESHOLD = 2.0;


// Invalid reading must persist before declaring fault.
const unsigned long FAULT_CONFIRM_TIME = 3000;


// Valid readings must persist before clearing fault.
const unsigned long FAULT_RECOVERY_TIME = 3000;


// =====================================================
// SENSOR DATA STRUCTURE
// =====================================================

struct SensorData
{
  float raw = 0;
  float adcVoltage = 0;
  float mqVoltage = 0;

  float Rs = 0;
  float ratio = 0;

  bool valid = false;
  bool fault = false;
  bool gasDetected = false;

  unsigned long faultStart = 0;
  unsigned long recoveryStart = 0;

  unsigned long gasStart = 0;
  unsigned long gasClearStart = 0;
};


// One MQ-2 per room
SensorData MQ1;


// =====================================================
// SYSTEM STATES
// =====================================================

bool sampled = false;
uint32_t warmupStarted = 0;
bool warmingUp = true;
bool resetClearTiming = false, resetClearReady = false;
uint32_t resetClearSince = 0, lastResetSample = 0;

uint32_t warmupRemainingMs() {
  const uint32_t elapsed = millis() - warmupStarted;
  return elapsed < Config::MQ2_WARMUP_MS ? Config::MQ2_WARMUP_MS - elapsed : 0;
}


// =====================================================
// READ MCP3008
// =====================================================

uint16_t readMCP3008(uint8_t channel)
{
  if (channel > 7)
    return 0;

  SPI.beginTransaction(
    SPISettings(500000, MSBFIRST, SPI_MODE0)
  );

  digitalWrite(MCP_CS, LOW);

  SPI.transfer(0x01);

  uint8_t highByte =
    SPI.transfer(0x80 | (channel << 4));

  uint8_t lowByte =
    SPI.transfer(0x00);

  digitalWrite(MCP_CS, HIGH);

  SPI.endTransaction();

  return ((highByte & 0x03) << 8)
         | lowByte;
}


// =====================================================
// AVERAGE ADC
// =====================================================

float readAverageADC(uint8_t channel)
{
  const int samples = 20;

  uint32_t total = 0;

  for (int i = 0; i < samples; i++)
  {
    total += readMCP3008(channel);
    delay(2);
  }

  return total / (float)samples;
}


// =====================================================
// UPDATE ONE SENSOR
// =====================================================

void updateSensor(
  SensorData &sensor,
  uint8_t channel,
  float Ro
)
{
  // ---------------------------------------------
  // Read MCP3008
  // ---------------------------------------------

  sensor.raw =
    readAverageADC(channel);


  // Voltage at MCP3008 input
  sensor.adcVoltage =
    (sensor.raw / 1023.0) * VREF;


  // Actual MQ-2 AO voltage
  sensor.mqVoltage =
    sensor.adcVoltage * DIVIDER_GAIN;


  // ---------------------------------------------
  // CHECK ELECTRICAL VALIDITY
  // ---------------------------------------------

  sensor.valid =
    sensor.raw > RAW_FAULT_THRESHOLD &&
    sensor.mqVoltage > 0.001 &&
    sensor.mqVoltage < VC;

  // Keep diagnostics, but never accumulate startup alarm/fault evidence.
  if (warmingUp) {
    sensor.gasDetected = sensor.fault = false;
    sensor.gasStart = sensor.gasClearStart = 0;
    sensor.faultStart = sensor.recoveryStart = 0;
    sensor.Rs = sensor.valid ? RL * ((VC - sensor.mqVoltage) / sensor.mqVoltage) : 0;
    sensor.ratio = sensor.valid ? sensor.Rs / Ro : 0;
    return;
  }


  // =================================================
  // FAULT LOGIC
  // =================================================

  if (!sensor.valid)
  {
    // Invalid readings break continuous gas confirmation/clearing.
    sensor.gasStart = 0;
    sensor.gasClearStart = 0;
    // Preserve an already latched detection until valid readings clear it.
    // Invalid reading detected

    sensor.recoveryStart = 0;

    if (sensor.faultStart == 0)
    {
      sensor.faultStart = millis();
    }

    // Invalid continuously for 3 seconds
    if (
      millis() - sensor.faultStart
      >= FAULT_CONFIRM_TIME
    )
    {
      sensor.fault = true;
    }

    return;
  }


  // Sensor reading is valid
  sensor.faultStart = 0;


  // If previously faulty, require valid readings
  // for several seconds before declaring healthy.
  if (sensor.fault)
  {
    if (sensor.recoveryStart == 0)
    {
      sensor.recoveryStart = millis();
    }

    if (
      millis() - sensor.recoveryStart
      >= FAULT_RECOVERY_TIME
    )
    {
      sensor.fault = false;
      sensor.recoveryStart = 0;
    }
  }


  // =================================================
  // CALCULATE Rs
  // =================================================

  sensor.Rs =
    RL *
    ((VC - sensor.mqVoltage)
     / sensor.mqVoltage);


  // =================================================
  // CALCULATE Rs / Ro
  // =================================================

  sensor.ratio =
    sensor.Rs / Ro;


  // =================================================
  // GAS DETECTION LOGIC
  // =================================================

  if (!sensor.gasDetected)
  {
    // Sensor is currently NORMAL

    if (sensor.ratio < GAS_THRESHOLD)
    {
      if (sensor.gasStart == 0)
      {
        sensor.gasStart = millis();
      }

      // Must remain below threshold for 3 seconds
      if (
        millis() - sensor.gasStart
        >= GAS_CONFIRM_TIME
      )
      {
        sensor.gasDetected = true;

        sensor.gasStart = 0;
        sensor.gasClearStart = 0;
      }
    }
    else
    {
      sensor.gasStart = 0;
    }
  }

  else
  {
    // Sensor currently detecting gas.

    // Require ratio to rise ABOVE a different
    // threshold before clearing.
    if (sensor.ratio > GAS_CLEAR_THRESHOLD)
    {
      if (sensor.gasClearStart == 0)
      {
        sensor.gasClearStart = millis();
      }

      if (
        millis() - sensor.gasClearStart
        >= GAS_CLEAR_TIME
      )
      {
        sensor.gasDetected = false;

        sensor.gasClearStart = 0;
        sensor.gasStart = 0;
      }
    }
    else
    {
      sensor.gasClearStart = 0;
    }
  }
}


// =====================================================
// PRINT SENSOR
// =====================================================

void printSensor(
  const char* name,
  SensorData &sensor
)
{
  Serial.print(name);
  Serial.print(" | Raw: ");
  Serial.print(sensor.raw, 1);


  if (sensor.valid)
  {
    Serial.print(" | Rs: ");
    Serial.print(sensor.Rs, 2);
    Serial.print(" kOhm");

    Serial.print(" | Rs/Ro: ");
    Serial.print(sensor.ratio, 2);
  }
  else
  {
    Serial.print(" | INVALID");
  }


  Serial.print(" | Health: ");

  if (sensor.fault)
  {
    Serial.print("FAULT");
  }
  else if (!sensor.valid)
  {
    Serial.print("CHECKING");
  }
  else
  {
    Serial.print("HEALTHY");
  }


  Serial.print(" | Gas: ");

  if (sensor.gasDetected)
  {
    Serial.println("DETECTED");
  }
  else
  {
    Serial.println("NO");
  }
}



} // namespace

namespace Mq2 {
bool smokeAlarm() {
  return !warmingUp && MQ1.gasDetected;
}

bool confirmedClear() {
  return resetClearReady && !warmingUp && sampled && MQ1.valid && !MQ1.fault &&
      !MQ1.gasDetected && MQ1.ratio > GAS_CLEAR_THRESHOLD &&
      uint32_t(millis()-lastResetSample) <= Config::gasIntervalMs*2;
}
bool reading(bool& detected) {
  detected = smokeAlarm();
  return !warmingUp && sampled && MQ1.valid && !MQ1.fault;
}

void begin() {
  // Sensor power is not switched/verified: conservatively time from this boot.
  warmupStarted = millis();
  resetClearTiming = resetClearReady = false; lastResetSample = resetClearSince = 0;
  warmingUp = true;
  MQ1 = SensorData{};
  sampled = false;
  digitalWrite(Config::mcpCsPin, HIGH);
  pinMode(Config::mcpCsPin, OUTPUT);
  SPI.begin(Config::spiSckPin, Config::spiMisoPin,
            Config::spiMosiPin, Config::mcpCsPin);
  Serial.print("MQ1 Ro (kOhm): ");
  Serial.println(Ro1, 3);
}

void poll() {
  if (warmingUp && warmupRemainingMs() == 0) {
    // Discard every startup sample/timer before the first normal observation.
    MQ1 = SensorData{};
    sampled = false;
    warmingUp = false;
    Serial.println("MQ2 READY");
  }
  updateSensor(MQ1, MQ1_CHANNEL, Ro1);
  const uint32_t now=millis();
  const bool gap=sampled && uint32_t(now-lastResetSample)>Config::gasIntervalMs*2;
  lastResetSample=now;
  if (!warmingUp && MQ1.valid && !MQ1.fault && MQ1.ratio>GAS_CLEAR_THRESHOLD) {
    if (!resetClearTiming || gap) { resetClearTiming=true;resetClearSince=now; }
    resetClearReady=uint32_t(now-resetClearSince)>=GAS_CLEAR_TIME && !MQ1.gasDetected;
  } else { resetClearTiming=false;resetClearReady=false; }
  sampled = true;
}

const char* status() {
  if (warmingUp) return "WARMING_UP";
  if (!sampled) return "MQ SENSOR STARTING";
  if (MQ1.gasDetected) return MQ1.fault ? "SMOKE ALERT - SENSOR FAULT" : "SUSTAINED GAS/SMOKE ALERT";
  if (MQ1.fault) return "MQ SENSOR FAULT";
  if (!MQ1.valid) return "MQ SENSOR CHECKING";
  if (MQ1.gasStart) return "SMOKE CONFIRMATION PENDING";
  return nullptr;
}

void report() {
  printSensor("MQ1", MQ1);
  if (warmingUp) {
    const uint32_t remaining = warmupRemainingMs();
    Serial.printf("MQ2 WARMING_UP | Remaining: %lu s\n",
                  static_cast<unsigned long>(remaining / 1000 + (remaining % 1000 != 0)));
  }
  Serial.print("Gas status: ");
  const char* text = status();
  Serial.println(text ? text : "NORMAL");
}
} // namespace Mq2
