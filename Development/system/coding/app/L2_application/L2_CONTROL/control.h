/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L2_CONTROL CONTROL
 * @{
 * @file
 * L2 controller; single writer of mode state and owner of the network lease.
 */

#ifndef L2_CONTROL_H
#define L2_CONTROL_H

/** @brief Initialize the controller, show STARTUP_RUNNING, initialize L2_AUDIO and start the control thread. */
void control_init(void);

/** @brief Block until the P22 lamp test minimum elapses, then transition out of startup. */
void control_completeStartup(void);

#endif /* L2_CONTROL_H */

/** @} */
