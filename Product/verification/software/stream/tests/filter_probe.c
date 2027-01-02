#include "pilot_microphone.h"

#undef NDEBUG
#include <assert.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    assert(argc == 3);
    FILE *source = fopen(argv[1], "rb");
    FILE *destination = fopen(argv[2], "wb");
    int32_t stereo[256];
    int32_t mono[64];

    assert((source != NULL) && (destination != NULL));
    pilot_microphone_reset();

    while(fread(stereo, sizeof(stereo), 1U, source) == 1U)
    {
        pilot_microphone_decimate(stereo, mono);
        assert(fwrite(mono, sizeof(mono), 1U, destination) == 1U);
    }

    assert(feof(source) && !ferror(source));
    assert(fclose(source) == 0);
    assert(fclose(destination) == 0);
    return 0;
}
