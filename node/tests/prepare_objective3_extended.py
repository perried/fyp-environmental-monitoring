"""Derive the expanded runner from the preserved starter without altering its model."""
from pathlib import Path
root=Path(__file__).resolve().parents[2]
source=(root/'node/evaluation/objective3/starter/objective3_host_test.cpp').read_text()
source=source.replace('#include "Objective3Aggregator.h"',
                      '#include "../test/Objective3Bench/Objective3Aggregator.h"')
source=source.replace('static FILE* captureOut = NULL;', '''static FILE* captureOut = NULL;
static FILE* allCapture = NULL;
static const char* currentScenario = "";
static int currentTrial = 0;''')
source=source.replace('  if (captureOut != NULL) fprintf(captureOut,',
    '  if (allCapture != NULL) fprintf(allCapture, "%s %d %s %s\\n", currentScenario, currentTrial, topic(e.mode), payload);\n  if (captureOut != NULL) fprintf(captureOut,')
source=source.replace('  Aggregator a;', '  currentScenario=scenario; currentTrial=trialId;\n  Aggregator a;')
source=source.replace('  printf("scenario,trial,mode,',
    '  allCapture = fopen("extended-wire.log", "w"); assert(allCapture != NULL);\n  printf("scenario,trial,mode,')
source=source.replace('i<20','i<100').replace('40 simulated','200 simulated')
source=source.replace('20 independent positive trials and 20 negative',
                      '100 seeded positive trials and 100 negative')
(root/'node/tests/objective3_host_test.cpp').write_text(source)
