# Digital stethoscope product

`Product/` turns the thesis prototype into a product: a custom PCB, a housing, a chestpiece
adapter, product firmware and the evidence a medical device needs. The prototype it builds on is
described in [Development/system](../Development/system/README.md); that tree stays the reference
for the MVP and is not edited for product work.

| Folder | Content |
|---|---|
| [requirements](requirements/README.md) | Product needs and requirements that extend or replace the MVP requirements |
| [hardware](hardware/README.md) | Altium Designer project, libraries and released manufacturing data of the custom PCB |
| [mechanical](mechanical/README.md) | Fusion designs of the housing and the chestpiece-to-microphone adapter, with exports |
| [firmware](firmware/README.md) | Zephyr board definition of the custom PCB and product-only firmware configuration |
| [verification](verification/README.md) | Product tests: board bring-up, acoustics, power, mechanics, EMC pre-compliance |
| [production](production/README.md) | Assembly instructions, end-of-line test and labelling for built units |
| [regulatory](regulatory/README.md) | Intended purpose, classification, risk management and the technical documentation |

## Branches

`epic/product` collects all product work. It branches from `integration` and takes every
`integration` change by merge:

```sh
git fetch origin
git switch epic/product
git merge origin/integration
```

- Product work goes on a branch from `epic/product` and returns to it by pull request.
- Firmware fixes and features that the MVP also needs go into `integration` first and reach
  `epic/product` with the next merge. Only product-specific firmware lives in `Product/firmware`.
- Product work does not edit `Development/system/`, so the merges from `integration` stay free of
  conflicts.

## Binary files

CAD sources and exports (`.SchDoc`, `.PcbDoc`, libraries, `.f3d`, STEP, STL, 3MF, PDF and ZIP)
are stored with Git LFS through [.gitattributes](.gitattributes). Run `git lfs install` once per
machine before the first commit of such a file. [.gitignore](.gitignore) excludes Altium's
history, previews, logs and generated outputs.
