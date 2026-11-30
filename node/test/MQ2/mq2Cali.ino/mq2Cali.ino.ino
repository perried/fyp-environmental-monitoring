#include <SPI.h>

// =====================================================
// MCP3008 SPI CONNECTIONS
// =====================================================

#define MCP_CS   5
#define SPI_SCK  18
#define SPI_MISO 19
#define SPI_MOSI 23

#define MQ1_CHANNEL 0
#define MQ2_CHANNEL 1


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
const float RS2_CLEAN = 63.5;   // kOhm

// Individual sensor Ro
const float Ro1 =
  RS1_CLEAN / CLEAN_AIR_FACTOR;

const float Ro2 =
  RS2_CLEAN / CLEAN_AIR_FACTOR;


// =====================================================
// GAS DETECTION SETTINGS
// =====================================================

// PROVISIONAL threshold.
//
// Lower Rs/Ro means stronger MQ-2 response.
//
// Clean air should normally be higher.
// Current threshold is only for prototype testing.
const float GAS_THRESHOLD = 4.5;


// Hysteresis:
//
// Sensor detects below 6.0
// but must recover above 6.5 before clearing.
//
// This stops:
// 5.99 -> alarm
// 6.01 -> clear
// 5.98 -> alarm
// etc.
//
const float GAS_CLEAR_THRESHOLD = 5.5;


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


// Two MQ-2 sensors
SensorData MQ1;
SensorData MQ2;


// =====================================================
// SYSTEM STATES
// =====================================================

enum SystemState
{
  SYSTEM_NORMAL,

  UNCONFIRMED_MQ1,
  UNCONFIRMED_MQ2,

  CONFIRMED_GAS_ALERT,

  DEGRADED_MQ1_FAULT,
  DEGRADED_MQ2_FAULT,

  ALERT_MQ1_FAULT,
  ALERT_MQ2_FAULT,

  SENSOR_SYSTEM_FAILURE
};


SystemState currentState;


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


  // =================================================
  // FAULT LOGIC
  // =================================================

  if (!sensor.valid)
  {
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
// MULTI-SENSOR VALIDATION
// =====================================================

SystemState determineSystemState()
{
  // ---------------------------------------------
  // BOTH SENSORS FAILED
  // ---------------------------------------------

  if (MQ1.fault && MQ2.fault)
  {
    return SENSOR_SYSTEM_FAILURE;
  }


  // ---------------------------------------------
  // MQ1 FAILED
  // ---------------------------------------------

  if (MQ1.fault)
  {
    // MQ2 still detects gas
    if (MQ2.gasDetected)
    {
      return ALERT_MQ1_FAULT;
    }

    return DEGRADED_MQ1_FAULT;
  }


  // ---------------------------------------------
  // MQ2 FAILED
  // ---------------------------------------------

  if (MQ2.fault)
  {
    // MQ1 still detects gas
    if (MQ1.gasDetected)
    {
      return ALERT_MQ2_FAULT;
    }

    return DEGRADED_MQ2_FAULT;
  }


  // =================================================
  // BOTH SENSORS HEALTHY
  // =================================================


  // Both detect gas
  if (
    MQ1.gasDetected &&
    MQ2.gasDetected
  )
  {
    return CONFIRMED_GAS_ALERT;
  }


  // MQ1 detects but MQ2 doesn't
  if (
    MQ1.gasDetected &&
    !MQ2.gasDetected
  )
  {
    return UNCONFIRMED_MQ1;
  }


  // MQ2 detects but MQ1 doesn't
  if (
    !MQ1.gasDetected &&
    MQ2.gasDetected
  )
  {
    return UNCONFIRMED_MQ2;
  }


  return SYSTEM_NORMAL;
}


// =====================================================
// CONVERT STATE TO TEXT
// =====================================================

const char* stateToText(SystemState state)
{
  switch (state)
  {
    case SYSTEM_NORMAL:
      return "NORMAL";


    case UNCONFIRMED_MQ1:
      return "UNCONFIRMED - MQ1 ONLY";


    case UNCONFIRMED_MQ2:
      return "UNCONFIRMED - MQ2 ONLY";


    case CONFIRMED_GAS_ALERT:
      return "CONFIRMED GAS/SMOKE ALERT";


    case DEGRADED_MQ1_FAULT:
      return "DEGRADED - MQ1 FAULT";


    case DEGRADED_MQ2_FAULT:
      return "DEGRADED - MQ2 FAULT";


    case ALERT_MQ1_FAULT:
      return "ALERT - MQ1 FAULT, MQ2 DETECTING";


    case ALERT_MQ2_FAULT:
      return "ALERT - MQ2 FAULT, MQ1 DETECTING";


    case SENSOR_SYSTEM_FAILURE:
      return "CRITICAL - BOTH MQ SENSORS FAILED";
  }

  return "UNKNOWN";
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


// =====================================================
// SETUP
// =====================================================

void setup()
{
  Serial.begin(115200);

  pinMode(MCP_CS, OUTPUT);

  digitalWrite(
    MCP_CS,
    HIGH
  );


  SPI.begin(
    SPI_SCK,
    SPI_MISO,
    SPI_MOSI,
    MCP_CS
  );


  delay(1000);


  Serial.println();
  Serial.println(
    "======================================"
  );

  Serial.println(
    "CEMS MQ-2 MULTI-SENSOR VALIDATION"
  );

  Serial.println(
    "======================================"
  );

  Serial.println();


  Serial.print("MQ1 Ro: ");
  Serial.print(Ro1, 3);
  Serial.println(" kOhm");


  Serial.print("MQ2 Ro: ");
  Serial.print(Ro2, 3);
  Serial.println(" kOhm");


  Serial.print("Gas threshold: ");
  Serial.println(GAS_THRESHOLD);


  Serial.print("Clear threshold: ");
  Serial.println(GAS_CLEAR_THRESHOLD);


  Serial.println();
}


// =====================================================
// LOOP
// =====================================================

void loop()
{
  // Read and process both sensors
  updateSensor(
    MQ1,
    MQ1_CHANNEL,
    Ro1
  );

  updateSensor(
    MQ2,
    MQ2_CHANNEL,
    Ro2
  );


  // Determine overall system state
  currentState =
    determineSystemState();


  // ---------------------------------------------
  // DISPLAY RESULTS
  // ---------------------------------------------

  Serial.println(
    "--------------------------------------"
  );


  printSensor(
    "MQ1",
    MQ1
  );


  printSensor(
    "MQ2",
    MQ2
  );


  Serial.print("SYSTEM: ");

  Serial.println(
    stateToText(currentState)
  );


  Serial.println();


  delay(500);
}