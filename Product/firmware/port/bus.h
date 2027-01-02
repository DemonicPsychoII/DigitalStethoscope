#ifndef PILOT_BUS_H
#define PILOT_BUS_H

/** I2C0 is shared by the U7 codec, U16 port expander and fuel gauge. */
int board_bus_take(void);
void board_bus_release(void);

#endif
