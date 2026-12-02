# Audio detailed design

[Interfaces and behavior](interfaces-and-behavior.md) define the `L1_I2S` service boundary, the
`L2_AUDIO` block loop and states, stream configuration and rationale, sizing, Start and Stop order,
fault handling, filter signal flow and BPM coverage of the audio path. The
[AUDIO architecture](../../architecture/AUDIO/README.md) defines the responsibilities. The
[audio parameters](parameters.md) and the cross-module parameter
[P11](../cross-module.md#p11) hold the values. The
[listening filter and BPM analysis design](audio-processing.md) defines the filter characteristics,
the switching between listening filters, the listening volume and peak limiting and the reduction of the analysis input to the envelope
([puml/analysis-input-reduction.puml](puml/analysis-input-reduction.puml)).
