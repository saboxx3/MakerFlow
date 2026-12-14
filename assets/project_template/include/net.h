#pragma once

// Non-blocking Wi-Fi station with exponential-backoff reconnect.
void netBegin();
void netLoop();
bool netConnected();
