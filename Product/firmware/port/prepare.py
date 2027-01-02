"""Generate pilot communication, radio and setup page sources from the pinned thesis snapshot."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

FIRMWARE = Path(__file__).resolve().parents[1]
THESIS = FIRMWARE.parents[1] / "Development/system/coding/app"


def original(relative: str):
    data = (THESIS / relative).read_bytes()
    checksums = {}
    for entry in (FIRMWARE / "upstream.sha256").read_text(encoding="utf-8-sig").splitlines():
        if entry.strip() and not entry.startswith("#"):
            key, name = entry.split("  ", 1)
            checksums[name] = key
    if checksums[relative] != sha256(data).hexdigest():
        raise ValueError(f"Unrecognized upstream file {relative}")
    return data.decode("utf-8").replace("\r\n", "\n")


def once(body, before, after):
    if body.count(before) != 1:
        raise ValueError(f"Expected a single anchor {before!r}")
    return body.replace(before, after)


def build_wifi():
    text = original("L1_services/L1_WIFI/wifi.c")
    text = once(text, '#include "wifi.h"', '#include "wifi.h"\n#include "access.h"')
    text = once(text, "(passwordLength == 0U) || ", "")
    text = once(text, "    case WIFI_SECURITY_TYPE_NONE:\n    case WIFI_SECURITY_TYPE_PSK:",
                "    case WIFI_SECURITY_TYPE_PSK:")
    text = once(text, "            .security = WIFI_SECURITY_TYPE_NONE,\n",
                "            .security = WIFI_SECURITY_TYPE_PSK,\n")
    text = once(text, """        if(passwordLength != 0U)
        {
            parameters.security = WIFI_SECURITY_TYPE_PSK;
        }

""", "")
    text = once(text, "        char name[WIFI_HOTSPOT_NAME_SIZE];", """        char name[WIFI_HOTSPOT_NAME_SIZE];
        uint8_t temporaryKey[ACCESS_KEY_LENGTH + 1U];
        result = access_prepare(temporaryKey);
        if(result != 0)
        {
            return result;
        }""")
    text = once(text, ".security = WIFI_SECURITY_TYPE_NONE, /* The setup hotspot is open. */",
                """.security = WIFI_SECURITY_TYPE_PSK,
            .psk = temporaryKey,
            .psk_length = ACCESS_KEY_LENGTH,""")
    text = once(text, "        result = net_mgmt(NET_REQUEST_WIFI_AP_ENABLE, wifi_HotspotInterface, &parameters, sizeof(parameters));",
                """        /* The ESP driver selects AP mode before setting the new key. Stop the scan radio first. */
        if(esp_wifi_stop() != ESP_OK)
        {
            access_forget(temporaryKey, sizeof(temporaryKey));
            access_clear();
            return -EIO;
        }
        result = net_mgmt(NET_REQUEST_WIFI_AP_ENABLE, wifi_HotspotInterface, &parameters, sizeof(parameters));""")
    text = once(text, "            if(!configurationIsRead)",
                """            if(!configurationIsRead ||
               (hotspotConfiguration.ap.authmode != WIFI_AUTH_WPA2_PSK) ||
               (memcmp(hotspotConfiguration.ap.password, temporaryKey, sizeof(temporaryKey)) != 0))""")
    text = once(text, "            (void)memset(&hotspotConfiguration, 0, sizeof(hotspotConfiguration));\n        }",
                """            access_forget(&hotspotConfiguration, sizeof(hotspotConfiguration));
        }
        access_forget(temporaryKey, sizeof(temporaryKey));""")
    text = once(text, "int wifi_stopHotspot(void)\n{", "int wifi_stopHotspot(void)\n{\n    access_clear();")
    return text + """
#ifdef CONFIG_ESP32_WIFI_STA_RECONNECT
#error The communication worker must own all reassociation attempts
#endif

bool pilot_wifi_halt(void);

bool pilot_wifi_halt(void)
{
    access_clear();
    const int disconnectResult = wifi_disconnect();
    /* Stopping an ESP32 AP in APSTA mode can leave the station driver running. */
    const int driverResult = esp_wifi_stop();
    return disconnectResult == 0 && driverResult == ESP_OK &&
           !wifi_isConnected() && !atomic_get(&wifi_StationIsActive);
}
"""


def build_communication():
    text = original("L2_application/L2_COMMUNICATION/communication.c")
    text = once(text, '#include "communication.h"', '#include "communication.h"\n#include "access.h"')
    text = once(text, '#define COMMUNICATION_PUBLIC_NTP_SERVER                    "pool.ntp.org"   /**< Public NTP server for time synchronization. */',
                '#define COMMUNICATION_LAB_NTP_SERVER "time.b117.test"')
    text = once(text, "wifi_startTimeSynchronization(COMMUNICATION_PUBLIC_NTP_SERVER)",
                "wifi_startTimeSynchronization(COMMUNICATION_LAB_NTP_SERVER)")
    text = once(text, """    /* On failure the stored network cannot be read either, so setup opens. */
    (void)storage_init();

""", "")
    text = once(text, """        LOG_INF("No stored Wi-Fi network; opening setup");
        communication_runSetup();""", '        LOG_INF("Hold the button for Wi-Fi setup");')
    text = once(text, 'LOG_ERR("RECONNECT_FAILURE (%d); opening setup", result);',
                'LOG_ERR("RECONNECT_FAILURE (%d)", result);')
    text = once(text, """            communication_RecoveryIsAllowed = false;

            communication_runSetup();""","""            communication_RecoveryIsAllowed = false;""")
    text = once(text, """        LOG_DBG("Connecting to \\"%s\\"", communication_StoredNetwork.name);""",
                """        if(communication_isSetupRequested())
        {
            return;
        }
        LOG_DBG("Connecting to configured network");""")
    text = once(text, "void communication_init(void)", """static bool pilotProfileLoaded;
static bool pilotProfileConfigured;
static atomic_t pilotSecureTransport;
static atomic_t pilotShutdownRequested;
static atomic_t pilotShutdownComplete;

bool pilot_wifi_halt(void);
void pilot_radio_shutdown(void);
bool pilot_radio_stopped(void);
static int pilot_forgetTransport(void);

void pilot_radio_shutdown(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool first = !atomic_get(&pilotShutdownRequested);
    if(first)
    {
        atomic_set(&pilotShutdownRequested, 1);
        communication_ListeningIsRequested = true;
        communication_SetupIsRequested = false;
    }
    k_spin_unlock(&communication_ControlLock, key);
    if(first)
    {
        k_sem_give(&communication_ControlChanged);
    }
}

bool pilot_radio_stopped(void)
{
    return atomic_get(&pilotShutdownComplete) != 0;
}

static void pilot_finishRadio(void)
{
    /* A listening pause retains the station and may have latched a service-stop failure. */
    const int portalResult = portal_stop();
    if(communication_PendingWork & COMMUNICATION_WORK_DHCP)
    {
        (void)wifi_stopDHCPServer();
    }
    if(communication_PendingWork & COMMUNICATION_WORK_HOTSPOT)
    {
        (void)wifi_stopHotspot();
    }
    const bool transportIdle = !(communication_PendingWork & COMMUNICATION_WORK_SECURE_CONNECTION);
    const bool transportStopped = transportIdle && pilot_forgetTransport() == 0;
    const bool radioStopped = pilot_wifi_halt();
    if(portalResult != 0 || !transportStopped || !radioStopped ||
       communication_CleanupFaultIsLatched || communication_PendingWork != 0U)
    {
        communication_latchCleanupFault();
        return;
    }
    atomic_set(&pilotShutdownComplete, 1);
}

enum access_state access_state_get(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    enum access_state state = ACCESS_INITIALIZING;
    if(atomic_get(&pilotShutdownRequested) || communication_State == COMMUNICATION_STATE_OFFLINE)
    {
        state = ACCESS_UNAVAILABLE;
    }
    else if(pilotProfileLoaded)
    {
        if(!communication_WiFiIsConfigured)
        {
            state = ACCESS_NO_NETWORK;
        }
        else if(!pilotProfileConfigured)
        {
            state = ACCESS_NO_PROFILE;
        }
        else if(!atomic_get(&pilotSecureTransport))
        {
            state = ACCESS_VERIFYING;
        }
        else
        {
            state = communication_DeliveryIsPossible ? ACCESS_READY : ACCESS_REGISTERING;
        }
    }
    k_spin_unlock(&communication_ControlLock, key);
    return state;
}

void communication_init(void)""")
    text = once(text, "    communication_WiFiIsConfigured = communication_StoredNetworkIsValid;",
                """    pilotProfileLoaded = true;
    pilotProfileConfigured = (communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED);
    communication_WiFiIsConfigured = communication_StoredNetworkIsValid;""")
    text = once(text, "    communication_TransportIsVerified = false;",
                "    communication_TransportIsVerified = false;\n    atomic_clear(&pilotSecureTransport);")
    text = once(text, "        communication_TransportIsVerified = true;",
                "        communication_TransportIsVerified = true;\n        atomic_set(&pilotSecureTransport, 1);")
    text = once(text, "#define COMMUNICATION_CONNECTION_CHECK_INTERVAL_S (2 * 60)",
                "#define COMMUNICATION_CONNECTION_CHECK_INTERVAL_S (2)")
    # The retained socket and the verified bit belong to one link. Reuse the
    # upstream cleanup path so that a failed close still disables the network.
    start = text.index("    communication_TransportIsVerified = false;")
    end = text.index("    /* The clock comes from this setup's own exchange", start)
    cleanup = text[start:end]
    text = once(text, cleanup, """    const int closeResult = pilot_forgetTransport();
    if(closeResult != 0)
    {
        return closeResult;
    }

""")
    definition = "static int communication_prepareSecureConnection(k_timepoint_t deadline)\n{"
    text = once(text, definition, "static int pilot_forgetTransport(void)\n{\n" +
                cleanup + "    return 0;\n}\n\n" + definition)
    call = '    int result = communication_retry(communication_tryConnect, network, attempts, COMMUNICATION_WORK_CONNECTION, "Connect");'
    text = once(text, call, """    const int closeResult = pilot_forgetTransport();
    if(closeResult != 0)
    {
        return closeResult;
    }
""" + call)
    text = once(text, "        const bool isAddressKnown = (wifi_getAddress(address, sizeof(address)) == 0);",
                """        communication_NextPreparationTime = sys_timepoint_calc(K_NO_WAIT);
        const bool isAddressKnown = (wifi_getAddress(address, sizeof(address)) == 0);""")
    text = once(text, "    communication_setState(COMMUNICATION_STATE_SETUP);",
                """    communication_setState(COMMUNICATION_STATE_SETUP);
    communication_RecoveryIsAllowed = communication_StoredNetworkIsValid;
    if(pilot_forgetTransport() != 0)
    {
        communication_setState(COMMUNICATION_STATE_RUNNING);
        return;
    }
    if(wifi_isConnected() && (wifi_disconnect() != 0))
    {
        communication_latchCleanupFault();
        communication_setState(COMMUNICATION_STATE_RUNNING);
        return;
    }""")
    text = once(text, "        communication_setState(COMMUNICATION_STATE_OFFLINE);",
                """        /* No station interface exists. The worker exits without starting any services. */
        atomic_set(&pilotShutdownComplete, 1);
        communication_setState(COMMUNICATION_STATE_OFFLINE);""")
    text = once(text, "    (void)k_thread_create(&communication_ThreadData,", """    if(atomic_get(&pilotShutdownRequested))
    {
        return;
    }
    (void)k_thread_create(&communication_ThreadData,""")
    text = once(text, "    switch(event)", """    if(atomic_get(&pilotShutdownRequested))
    {
        k_spin_unlock(&communication_ControlLock, key);
        return -ENETDOWN;
    }
    switch(event)""")
    text = once(text, "        if(communication_DeliveryIsPending)\n        {\n            result = -EBUSY;",
                """        if(atomic_get(&pilotShutdownRequested))
        {
            result = -ENETDOWN;
        }
        else if(communication_DeliveryIsPending)
        {
            result = -EBUSY;""")
    text = once(text, """        for(;;)
        {
            communication_runIdleCycle();
        }""", """        while(!atomic_get(&pilotShutdownRequested))
        {
            communication_runIdleCycle();
        }
        pilot_finishRadio();""")
    text = once(text, "            (void)k_sem_take(&communication_ControlChanged, sys_timepoint_timeout(deadline));",
                """            if(!atomic_get(&pilotShutdownRequested))
            {
                (void)k_sem_take(&communication_ControlChanged, sys_timepoint_timeout(deadline));
            }""")

    for suffix in (";", "\n{"):
        declaration = "static void communication_saveNetwork(const struct wifi_network *network)" + suffix
        text = once(text, declaration, declaration.replace("void", "bool"))
    text = once(text, "        communication_saveNetwork(network);", """        if(!communication_saveNetwork(network))
        {
            access_forget(network->password, sizeof(network->password));
            if(!communication_CleanupFaultIsLatched)
            {
                (void)communication_waitForCondition(COMMUNICATION_WAIT_DELAY, K_SECONDS(COMMUNICATION_RESULT_DISPLAY_S));
            }
            return -ECANCELED;
        }""")
    start = text.index("    /* The user needs the address to find the device")
    end = text.index("\n}", start)
    text = once(text, text[start:end], """    if(result != 0)
    {
        /* Leave the prior flash record untouched. A new setup is required in this boot. */
        communication_RecoveryIsAllowed = false;
        communication_StoredNetworkIsValid = false;
        access_forget(&communication_StoredNetwork, sizeof(communication_StoredNetwork));
        communication_publishDeliveryPrerequisites();
        if(wifi_disconnect() != 0)
        {
            communication_stopWiFiWork();
            (void)pilot_wifi_halt();
            communication_latchCleanupFault();
        }
        LOG_ERR("WIFI_SETTINGS_SAVE_FAILURE (%d); network not saved", result);
        communication_reportFeedback(FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE);
        portal_setStatus(PORTAL_STATUS_SAVE_FAILED, result);
        return false;
    }

    (void)wifi_getAddress(address, sizeof(address));
    portal_setAddress(address);
    communication_StoredNetwork = *network;
    communication_StoredNetworkIsValid = true;
    communication_RecoveryIsAllowed = true;
    communication_publishDeliveryPrerequisites();
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTED);
    portal_setStatus(PORTAL_STATUS_CONNECTED, 0);
    return true;""")
    return text


def build_portal():
    return once(
        original("L1_services/L1_PORTAL/portal.html"),
        "showMessage('Connected, but the network could not be saved; it is lost at the next restart.' + causeText + addressText, true);",
        "showMessage('Wi-Fi settings could not be saved. Set up Wi-Fi again on the device.' + causeText, true);",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    folder = parser.parse_args().destination
    folder.mkdir(exist_ok=True, parents=True)
    for name, source in [
        ("wifi.c", build_wifi()),
        ("communication.c", build_communication()),
        ("portal.html", build_portal()),
    ]:
        target = folder / name
        if not target.is_file() or source != target.read_text(encoding="utf-8"):
            target.write_text(source, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
