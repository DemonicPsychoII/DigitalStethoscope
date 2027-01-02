"""Generate the transverse SW2 contact model from B117P3-T land pairs and a half turn."""


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def generate(work):
    signals = ("FILTER_RAW", "FILTER_MURMUR", "FILTER_BPM")
    lands = dict(enumerate(("FILTER_RAW", "FILTER_MURMUR", "GND", "FILTER_BPM") * 2, 1))
    opposite = {pin: 9 - pin for pin in lands}
    measurements = []
    output = ["struct contact_state { unsigned released, driven; };",
              "static const struct contact_state contacts[2][8][8] = {"]
    for turned in (False, True):
        terminals = {pin: lands[opposite[pin] if turned else pin] for pin in lands}
        # C&K JS series I-51 shows throw a and marks 3 and 7 common. Verify b and c on a loose unit.
        throws = (4, 2, 1) if turned else (1, 2, 4)
        output.append("    {")
        for front in range(8):
            row = []
            for back in range(8):
                edges = [(terminals[3 + offset], terminals[throw + offset])
                         for offset, stops in ((0, front), (4, back))
                         for index, throw in enumerate(throws) if stops & (1 << index)]

                def low_mask(sinking):
                    low = {"GND"}
                    if sinking:
                        low.add("FILTER_MURMUR")
                    while True:
                        count = len(low)
                        for edge in edges:
                            if low.intersection(edge):
                                low.update(edge)
                        if len(low) == count:
                            return sum(1 << index for index, name in enumerate(signals) if name in low)

                released, driven = low_mask(False), low_mask(True)
                row.append("{%d, %d}" % (released, driven))
                if front == back and front in (1, 2, 4):
                    measurements.append({"rotation_degrees": 270 if turned else 90,
                                         "physical_stop": {1: "left", 2: "centre", 4: "right"}[front],
                                         "joined_nets": list(edges[0]), "released": released,
                                         "if_gpio21_sinks": driven})
            output.append("        {" + ", ".join(row) + "},")
        output.append("    },")
    output.append("};")
    require([m["released"] for m in measurements] == [1, 2, 4, 0, 2, 0], "passive signatures")
    require([m["if_gpio21_sinks"] for m in measurements] == [3, 2, 6] * 2, "driven signatures")
    (work / "contacts.h").write_text("\n".join(output) + "\n", encoding="utf-8")
    return {"terminals_to_lands_after_half_turn": opposite, "bits_from_low_to_high": signals,
            "nominal_contact_model": measurements, "independent_contact_patterns": 2 * 8 * 8}
