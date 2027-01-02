#ifndef PILOT_BOARD_H
#define PILOT_BOARD_H

#include <stdbool.h>
#include <stdint.h>
#include "pilot_display.h"

#include "controls.h"

int board_start(void);
int board_initializePanel(void);
int board_panel_start(void);
void board_release_power(void);
void board_clear_frames(void);
int board_set_brightness(unsigned duty_percent);
int board_sample_inputs(struct board_sample *sample, uint32_t now);
int board_render(const struct pilot_display *state);
int board_set_light(bool on);
void board_power_down(void);
int board_key(void);
#endif
