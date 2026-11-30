# Equipment-room threshold profile

Researched 21 October 2026. The default profile is a high-temperature threshold
of **27 degrees C** and a relative-humidity operating band of **40-55 %RH**.
It is an editable project operating policy, not a universal mandatory standard.

Sources:

- [ASHRAE Handbook, Data Centers and Telecommunication Facilities](https://handbook.ashrae.org/Handbooks/A23/SI/A23_Ch20/a23_ch20_si.aspx):
  recommended A1-A4 equipment-inlet temperature range is 18-27 degrees C.
  Its humidity envelope also includes dew-point and corrosion-dependent RH
  requirements. Recommended operating targets differ from allowable limits.
- [Dell EMC DD and PowerProtect, Air quality requirements](https://www.dell.com/support/manuals/en-us/data-domain-3300/dd_p_7.2_7.6_spec_guide/air-quality-requirements?guid=guid-8767eb07-eb35-444e-ab87-75b8c3cab755&lang=en-us):
  recommends 40-55 %RH for that equipment family. This manufacturer example
  supplies the project's initial RH band; other installed equipment may differ.

Current implementation monitors high temperature and a fixed RH band only.
It does not enforce ASHRAE's low-temperature or dew-point boundaries, establish
the equipment class/corrosion category, or prove every rack inlet is compliant.
Position the sensor to represent the monitored equipment and follow the actual
equipment manufacturer's specifications when choosing site overrides.

Missing existing device-site settings are initialized explicitly during this
rollout; saved custom settings and sample histories are preserved. New sites
receive this editable default automatically. See API.md for delivery revisions,
device acknowledgments, humidity/temperature confirmation and recovery rules.

Verification commands from the project root:

```powershell
python -m unittest discover -s backend/tests -v
node --test frontend/tests/*.test.cjs
& 'C:\Users\perie\AppData\Local\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe' compile --fqbn esp32:esp32:esp32 --build-path node/build-power-events node/EnvironmentalMonitor
```

Firmware must be uploaded before an existing ESP32 can receive configuration.
Compilation and simulated MQTT tests do not prove physical application. After
upload, verify the device acknowledgment, reboot/offline retention, an edited
threshold reaching the same node, and the real alert/control response.
