/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup COMMON_MAIN MAIN
 * @{
 * @file
 * Application entry point.
 */

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "communication.h"
#include "control.h"

LOG_MODULE_REGISTER(stethoscope_main, LOG_LEVEL_INF);

int main(void)
{
    LOG_INF("Initialize Digital Stethoscope Components...");

    control_init();
    communication_init();
    control_completeStartup();

    return 0;
}

/** @} */
