#define POWER_SENSE_PIN 27

void setup() {
  Serial.begin(115200);

  // PC817 collector has an external 10k pull-up to 3.3V
  pinMode(POWER_SENSE_PIN, INPUT);

  Serial.println("PC817 Power Outage Test");
  Serial.println("-----------------------");
}

void loop() {

  int powerState = digitalRead(POWER_SENSE_PIN);

  Serial.print("GPIO27 = ");
  Serial.print(powerState);

  if (powerState == LOW) {
    Serial.println("  -> 12V PRESENT | POWER NORMAL");
  }
  else {
    Serial.println("  -> 12V ABSENT | POWER OUTAGE DETECTED!");
  }

  delay(1000);
}