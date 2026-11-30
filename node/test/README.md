# Firmware tests

## Fan test

Open `FanTest/FanTest.ino` in Arduino IDE with ESP32 Dev Module selected.
Connect **GPIO32** to the fan relay/driver input (moved from GPIO18, now the
MCP3008 SPI clock). Use shared ground and a suitable fan supply/driver.
The test starts OFF and alternates OFF/ON every 10 seconds. Polarity defaults
to HIGH, matching the main firmware; change `FAN_ACTIVE_LEVEL` if required.
Serial Monitor at 115200 baud reports commands, not measured fan rotation.

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 node/test/FanTest
arduino-cli upload --fqbn esp32:esp32:esp32 --port COMx node/test/FanTest
arduino-cli monitor --port COMx --config baudrate=115200
```

Uploading replaces the monitoring firmware. Upload `node/EnvironmentalMonitor`
to restore it. Reset restarts the test; disconnect power to stop it.

## MQ-2 calibration test

`MQ2/mq2Cali.ino/mq2Cali.ino.ino` is the supplied standalone reference.
Its MCP3008 reader and calibration are integrated into the main firmware's
`Mq2.cpp`; see `../README.md` for wiring, thresholds and timing.
The standalone reference is unchanged. No hardware tests were performed here.
