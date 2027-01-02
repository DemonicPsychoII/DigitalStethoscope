#include "board.c"

#define main diagnostics_main
#include "diagnostics/main.c"
#undef main

void access_forget(void *bytes, unsigned size)
{
    memset(bytes, 0, size);
}

static void exercise_inputs(unsigned time)
{
    static const unsigned phases[] = {0, 1, 3, 2, 0, 2, 3, 1, 0};
    const unsigned phase = (time >= 200U && time <= 208U) ? phases[time - 200U] : 0U;

    lines[3][7].high = lines[3][1].high = !(phase & 2U);
    lines[3][39].high = lines[3][2].high = !(phase & 1U);
    lines[3][18].high = (time >= 300U);
    lines[3][21].high = (time < 300U || time >= 400U);
    lines[0][0].high = (time < 400U);
    lines[0][1].high = (time >= 300U);
    lines[3][3].high = (time < 500U && time != 190U);
}

static void test_shutdown(int expectedResult)
{
    elapsed = 0;
    writes = 0;
    polls = 0;
    started = false;
    CHECK(hold_power() == 0);
    CHECK(diagnostics_main() == expectedResult);
    CHECK(lines[3][45].output && !lines[3][45].high);
    const unsigned outputs[] = {4, 5, 8, 40, 41, 42};
    for(unsigned index = 0; index < ARRAY_SIZE(outputs); ++index)
    {
        CHECK(lines[3][outputs[index]].output && !lines[3][outputs[index]].high);
    }
    CHECK(!lines[3][46].high && !lines[3][17].high && !power);
}

int main(void)
{
    expected_writes = 240U;
    for(unsigned index = 0U; index < 49U; ++index)
    {
        lines[3][index].high = true;
    }

    soc = 80;
    millivolts = 3800;
    lines[0][0].high = false;
    lines[0][3].high = true;
    lines[0][4].high = true;
    lines[0][5].high = true;
    test_shutdown(-ENODATA);
    CHECK(elapsed >= 60000U && writes == expected_writes);

    lines[0][4].high = false;
    test_shutdown(-EIO);
    CHECK(elapsed < 200U);
    lines[0][4].high = true;
    lines[0][3].high = false;
    test_shutdown(-EIO);
    lines[0][0].high = false;
    lines[0][3].high = true;
    lines[3][3].high = false;
    test_shutdown(-ETIMEDOUT);
    CHECK(elapsed >= 7000U && elapsed < 7500U);
    lines[3][3].high = true;
    lines[0][0].high = true;
    test_shutdown(-EINVAL);
    on_sleep = exercise_inputs;
    test_shutdown(0);
    CHECK(elapsed >= 530U && elapsed < 540U);
    fail_gauge = true;
    test_shutdown(-ENODATA);
    fail_gauge = false;
    on_sleep = NULL;
    fail_write = 3U;
    test_shutdown(-EIO);
    CHECK(writes == fail_write);
    fail_write = 0;
    fail_expander = true;
    test_shutdown(-EIO);
    CHECK(writes == 0U);
    puts("PASS factory mute, power release, timeout, stuck key, charging, fault, panel and bus errors");
    return 0;
}
