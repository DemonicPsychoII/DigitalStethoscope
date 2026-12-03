# Product firmware

The application in [Development/system/coding/app](../../Development/system/coding/app/README.md)
is the firmware of the product as well. Improvements that the MVP also needs are made there, in
`integration`, and reach this branch by merge.

This folder holds only what the custom PCB adds:

| File | Content |
|---|---|
| [boards/digital_stethoscope_rev_b.overlay](boards/digital_stethoscope_rev_b.overlay) | Devicetree overlay of main board revision B: pin map, status light, volume wheels, DAC, fuel gauge, power hold |

Main board revision B carries the same ESP32-S3-WROOM-1-N16R8 module as the MVP's
ESP32-S3-DevKitC-1, so a product build uses the Zephyr board target of the DevKitC and adds the
overlay on top of the application's own overlay `boards/esp32s3_devkitc_procpu.overlay`. Run from
the repository root in the pinned Zephyr environment:

```sh
west build --pristine=always -b esp32s3_devkitc/esp32s3/procpu Development/system/coding/app \
  -d build-rev-b -- \
  -DEXTRA_DTC_OVERLAY_FILE=$PWD/Product/firmware/boards/digital_stethoscope_rev_b.overlay
```

The application derives its hardware options from the devicetree: without `io-channels` in
`zephyr,user` it reads no volume potentiometer, and a `pwm-leds` status light enables the LED
drivers. The overlay therefore needs no Kconfig fragment of its own.

Firmware updates use the USB-C port and the ESP32-S3's built-in USB-Serial-JTAG, as on the
MVP. The product has no update over the air.
