#pragma once
// Explicit timed manual control changes outputs, never the underlying alarm state.
inline bool safetyOutput(unsigned index, bool requested, bool automaticFan, bool smokeAlarm, bool manualOverride = false) {
  return manualOverride ? requested : requested || (index == 0 ? automaticFan : smokeAlarm);
}
