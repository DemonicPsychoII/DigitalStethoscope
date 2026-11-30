# Product firmware

The application in [Development/system/coding/app](../../Development/system/coding/app/README.md)
is the firmware of the product as well. Improvements that the MVP also needs are made there, in
`integration`, and reach this branch by merge.

This folder holds only what the custom PCB adds:

| Folder | Content |
|---|---|
| `boards/` | Zephyr board definition of the custom PCB (board YAML, devicetree, Kconfig defaults, pin control) |
| `product.conf` | Kconfig overlay for product builds, such as the release log level and security settings |

A product build selects the board and adds the overlay on top of the application:

```sh
west build -b <product-board> Development/system/coding/app -- \
  -DBOARD_ROOT=$PWD/Product/firmware \
  -DEXTRA_CONF_FILE=$PWD/Product/firmware/product.conf
```

Product-only modules that do not belong in the MVP application, such as battery monitoring or
the serial console on the USB port, start here and move into the application once `integration` takes them.

Firmware updates use the USB-C port and the ESP32-S3's built-in USB-Serial-JTAG, as on the
MVP. The product has no update over the air.
