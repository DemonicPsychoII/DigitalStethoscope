/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_FHIR
 * @{
 * @file
 * Implementation of the L1_FHIR module (P27).
 */

#include "fhir.h"

#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define FHIR_LATEST_UTC_SECONDS      (253402300799ULL) /**< 9999-12-31T23:59:59Z */
#define FHIR_MILLISECONDS_PER_SECOND (1000U)
#define FHIR_SECONDS_PER_DAY         (86400U)
#define FHIR_SECONDS_PER_HOUR        (3600U)
#define FHIR_SECONDS_PER_MINUTE      (60U)

#define FHIR_VITAL_SIGNS_CATEGORY_JSON "[{\"coding\":[{\"system\":\"http://terminology.hl7.org/CodeSystem/observation-category\",\"code\":\"vital-signs\"}]}]"
#define FHIR_HEART_RATE_CODE_JSON      "{\"coding\":[{\"system\":\"http://loinc.org\",\"code\":\"8867-4\"}]}"
#define FHIR_HEART_RATE_UNIT_JSON      "\"unit\":\"/min\",\"system\":\"http://unitsofmeasure.org\",\"code\":\"/min\""
#define FHIR_ERROR_ABSENT_REASON_JSON  "{\"coding\":[{\"system\":\"http://terminology.hl7.org/CodeSystem/data-absent-reason\",\"code\":\"error\"}]}"

#define FHIR_HTTP_200_OK                  (200U)
#define FHIR_HTTP_201_CREATED             (201U)
#define FHIR_HTTP_412_PRECONDITION_FAILED (412U)
#define FHIR_HTTP_501_NOT_IMPLEMENTED     (501U)
#define FHIR_HTTP_SERVER_ERROR_FIRST      (500U)
#define FHIR_HTTP_SERVER_ERROR_LAST       (599U)

#define FHIR_JSON_DEPTH_MAX                 (16U)
#define FHIR_JSON_FIRST_UNESCAPED_CHARACTER (0x20U)
#define FHIR_JSON_UNICODE_ESCAPE_DIGITS     (4U)

#define FHIR_RECORD_VERSION_OFFSET             (0U)
#define FHIR_RECORD_BASE_URL_OFFSET            (1U)
#define FHIR_RECORD_PHYSICAL_IDENTIFIER_OFFSET (FHIR_RECORD_BASE_URL_OFFSET + FHIR_BASE_URL_SIZE)
#define FHIR_RECORD_SERVER_DEVICE_ID_OFFSET    (FHIR_RECORD_PHYSICAL_IDENTIFIER_OFFSET + FHIR_PHYSICAL_IDENTIFIER_SIZE)

struct fhir_writer
{
    char *buffer;
    size_t capacity;
    size_t length;
    bool hasOverflowed;
};

struct fhir_json_scanner
{
    const char *text;
    size_t length;
    size_t position;
};

static const char fhir_HexDigits[] = "0123456789ABCDEF";

static bool fhir_prepareOutput(char *output, size_t capacity, size_t *length)
{
    if((output != NULL) && (capacity > 0U))
    {
        output[0] = '\0';
    }
    if(length != NULL)
    {
        *length = 0U;
    }
    return ((output != NULL) && (length != NULL));
}

static int fhir_finishFormatted(char *output, size_t capacity, size_t *length, int written)
{
    if((written < 0) || ((size_t)written >= capacity))
    {
        if(capacity > 0U)
        {
            output[0] = '\0';
        }
        *length = 0U;
        return -ENOSPC;
    }

    *length = (size_t)written;
    return 0;
}

static void fhir_beginWriter(struct fhir_writer *writer, char *buffer, size_t capacity)
{
    writer->buffer = buffer;
    writer->capacity = capacity;
    writer->length = 0U;
    writer->hasOverflowed = (capacity == 0U);
}

static void fhir_appendText(struct fhir_writer *writer, const char *text)
{
    if(writer->hasOverflowed)
    {
        return;
    }
    if(text == NULL)
    {
        writer->hasOverflowed = true;
        return;
    }

    const size_t textLength = strlen(text);
    if(textLength >= (writer->capacity - writer->length))
    {
        writer->hasOverflowed = true;
        return;
    }

    (void)memcpy(&writer->buffer[writer->length], text, textLength);
    writer->length += textLength;
}

static void fhir_appendFormat(struct fhir_writer *writer, const char *format, ...)
{
    if(writer->hasOverflowed)
    {
        return;
    }

    const size_t remaining = writer->capacity - writer->length;
    va_list arguments;
    va_start(arguments, format);
    const int written = vsnprintf(&writer->buffer[writer->length], remaining, format, arguments);
    va_end(arguments);

    if((written < 0) || ((size_t)written >= remaining))
    {
        writer->hasOverflowed = true;
        return;
    }

    writer->length += (size_t)written;
}

static void fhir_appendJsonString(struct fhir_writer *writer, const char *text)
{
    static const char escapedCharacters[] = "\"\\\b\f\n\r\t";
    static const char escapeLetters[] = "\"\\bfnrt";

    fhir_appendText(writer, "\"");
    for(const char *character = text; *character != '\0'; character++)
    {
        const unsigned char byte = (unsigned char)*character;
        const char *match = strchr(escapedCharacters, (int)byte);
        if(match != NULL)
        {
            char sequence[3] = {'\\', escapeLetters[match - escapedCharacters], '\0'};
            fhir_appendText(writer, sequence);
        }
        else if(byte < FHIR_JSON_FIRST_UNESCAPED_CHARACTER)
        {
            char sequence[sizeof("\\u0000")] = {'\\', 'u', '0', '0', fhir_HexDigits[byte >> 4U], fhir_HexDigits[byte & 0x0FU], '\0'};
            fhir_appendText(writer, sequence);
        }
        else
        {
            char literal[2] = {*character, '\0'};
            fhir_appendText(writer, literal);
        }
    }
    fhir_appendText(writer, "\"");
}

static int fhir_finishWriter(struct fhir_writer *writer, size_t *length)
{
    if(writer->hasOverflowed)
    {
        if(writer->capacity > 0U)
        {
            writer->buffer[0] = '\0';
        }
        *length = 0U;
        return -ENOSPC;
    }

    writer->buffer[writer->length] = '\0';
    *length = writer->length;
    return 0;
}

static bool fhir_isValidPhysicalIdentifier(const char *physicalIdentifier)
{
    const size_t prefixLength = sizeof(FHIR_PHYSICAL_IDENTIFIER_PREFIX) - 1U;
    const size_t identifierLength = FHIR_PHYSICAL_IDENTIFIER_SIZE - 1U;

    if((physicalIdentifier == NULL) || (strlen(physicalIdentifier) != identifierLength) || (strncmp(physicalIdentifier, FHIR_PHYSICAL_IDENTIFIER_PREFIX, prefixLength) != 0))
    {
        return false;
    }

    for(size_t index = prefixLength; index < identifierLength; index++)
    {
        const char digit = physicalIdentifier[index];
        if(!(((digit >= '0') && (digit <= '9')) || ((digit >= 'A') && (digit <= 'F'))))
        {
            return false;
        }
    }

    return true;
}

static bool fhir_isValidServerDeviceId(const char *serverDeviceId)
{
    if(serverDeviceId == NULL)
    {
        return false;
    }

    const size_t idLength = strlen(serverDeviceId);
    if((idLength == 0U) || (idLength > FHIR_SERVER_DEVICE_ID_MAX_LENGTH))
    {
        return false;
    }

    for(size_t index = 0U; index < idLength; index++)
    {
        const char character = serverDeviceId[index];
        const bool isAllowed = (((character >= 'A') && (character <= 'Z')) || ((character >= 'a') && (character <= 'z')) || ((character >= '0') && (character <= '9')) || (character == '-') || (character == '.'));
        if(!isAllowed)
        {
            return false;
        }
    }

    return true;
}

static bool fhir_hasValidMeasurementIdentity(const struct fhir_observation *observation)
{
    return ((observation != NULL) && fhir_isValidServerDeviceId(observation->serverDeviceId) && (observation->measurementEndUtcMilliseconds < FHIR_MILLISECONDS_PER_SECOND) && (observation->measurementEndUtcSeconds <= FHIR_LATEST_UTC_SECONDS));
}

static bool fhir_isValidObservation(const struct fhir_observation *observation)
{
    if(!fhir_hasValidMeasurementIdentity(observation))
    {
        return false;
    }
    if((observation->patientReference != NULL) && (observation->patientReference[0] == '\0'))
    {
        return false;
    }

    if(observation->kind == FHIR_OBSERVATION_KIND_HEART_RATE)
    {
        return ((observation->heartRateScaled > 0U) && (observation->heartRateDecimalPlaces <= FHIR_HEART_RATE_DECIMAL_PLACES_MAX));
    }

    return (observation->kind == FHIR_OBSERVATION_KIND_POOR_SIGNAL);
}

static void fhir_formatUtcTime(uint64_t utcSeconds, uint16_t milliseconds, const char *colonSeparator, char *destination, size_t capacity)
{
    /* Days since 1970-01-01 to a Gregorian calendar date in integer arithmetic (era of 400 years = 146097 days). */
    const uint64_t secondsOfDay = utcSeconds % FHIR_SECONDS_PER_DAY;
    const uint64_t shiftedDays = (utcSeconds / FHIR_SECONDS_PER_DAY) + 719468ULL;
    const uint64_t era = shiftedDays / 146097ULL;
    const uint64_t dayOfEra = shiftedDays - (era * 146097ULL);
    const uint64_t yearOfEra = (((dayOfEra - (dayOfEra / 1460ULL)) + (dayOfEra / 36524ULL)) - (dayOfEra / 146096ULL)) / 365ULL;
    const uint64_t dayOfYear = dayOfEra - (((365ULL * yearOfEra) + (yearOfEra / 4ULL)) - (yearOfEra / 100ULL));
    const uint64_t monthIndex = ((5ULL * dayOfYear) + 2ULL) / 153ULL;
    const unsigned int day = (unsigned int)((dayOfYear - (((153ULL * monthIndex) + 2ULL) / 5ULL)) + 1ULL);
    const unsigned int month = (unsigned int)((monthIndex < 10ULL) ? (monthIndex + 3ULL) : (monthIndex - 9ULL));
    const unsigned int year = (unsigned int)((yearOfEra + (era * 400ULL)) + ((month <= 2U) ? 1ULL : 0ULL));

    (void)snprintf(destination, capacity, "%04u-%02u-%02uT%02u%s%02u%s%02u.%03uZ", year, month, day, (unsigned int)(secondsOfDay / FHIR_SECONDS_PER_HOUR), colonSeparator, (unsigned int)((secondsOfDay % FHIR_SECONDS_PER_HOUR) / FHIR_SECONDS_PER_MINUTE), colonSeparator, (unsigned int)(secondsOfDay % FHIR_SECONDS_PER_MINUTE), (unsigned int)milliseconds);
}

static bool fhir_startsWithIgnoringCase(const char *text, const char *prefix, size_t prefixLength)
{
    for(size_t index = 0U; index < prefixLength; index++)
    {
        char textCharacter = text[index];
        char prefixCharacter = prefix[index];

        if(textCharacter == '\0')
        {
            return false;
        }
        if((textCharacter >= 'A') && (textCharacter <= 'Z'))
        {
            textCharacter = (char)((textCharacter - 'A') + 'a');
        }
        if((prefixCharacter >= 'A') && (prefixCharacter <= 'Z'))
        {
            prefixCharacter = (char)((prefixCharacter - 'A') + 'a');
        }
        if(textCharacter != prefixCharacter)
        {
            return false;
        }
    }

    return true;
}

static bool fhir_parseDeviceLocation(const char *location, const char *baseUrl, char *serverDeviceId)
{
    static const char devicePath[] = "/Device/";
    static const char historyPath[] = "/_history/";
    static const char schemeSeparator[] = "://";

    const char *schemeEnd = strstr(baseUrl, schemeSeparator);
    if(schemeEnd == NULL)
    {
        return false;
    }

    const size_t schemeLength = (size_t)(schemeEnd - baseUrl) + (sizeof(schemeSeparator) - 1U);
    const char *baseAuthorityEnd = strchr(&baseUrl[schemeLength], '/');
    const char *basePath = (baseAuthorityEnd != NULL) ? baseAuthorityEnd : "";

    if(!fhir_startsWithIgnoringCase(location, baseUrl, schemeLength))
    {
        return false;
    }

    /* A query or fragment also ends the authority (RFC 3986 section 3.2), so '?' and '#' never pass as part of it. */
    const size_t authorityLength = strcspn(&location[schemeLength], "/?#");
    const char *path = &location[schemeLength + authorityLength];
    const size_t basePathLength = strlen(basePath);

    if((authorityLength == 0U) || (strncmp(path, basePath, basePathLength) != 0) || (strncmp(&path[basePathLength], devicePath, sizeof(devicePath) - 1U) != 0))
    {
        return false;
    }

    const char *id = &path[(basePathLength + sizeof(devicePath)) - 1U];
    const char *idEnd = strchr(id, '/');
    const size_t idLength = (idEnd != NULL) ? (size_t)(idEnd - id) : strlen(id);

    if((idLength == 0U) || (idLength > FHIR_SERVER_DEVICE_ID_MAX_LENGTH))
    {
        return false;
    }

    char candidate[FHIR_SERVER_DEVICE_ID_SIZE];
    (void)memcpy(candidate, id, idLength);
    candidate[idLength] = '\0';

    if(!fhir_isValidServerDeviceId(candidate))
    {
        return false;
    }
    if((idEnd != NULL) && ((strncmp(idEnd, historyPath, sizeof(historyPath) - 1U) != 0) || !fhir_isValidServerDeviceId(&idEnd[sizeof(historyPath) - 1U])))
    {
        return false;
    }

    (void)memcpy(serverDeviceId, candidate, idLength + 1U);
    return true;
}

static void fhir_skipJsonWhitespace(struct fhir_json_scanner *scanner)
{
    while(scanner->position < scanner->length)
    {
        const char character = scanner->text[scanner->position];
        if((character != ' ') && (character != '\t') && (character != '\n') && (character != '\r'))
        {
            break;
        }
        scanner->position++;
    }
}

static bool fhir_consumeJsonCharacter(struct fhir_json_scanner *scanner, char expected)
{
    fhir_skipJsonWhitespace(scanner);

    if((scanner->position < scanner->length) && (scanner->text[scanner->position] == expected))
    {
        scanner->position++;
        return true;
    }

    return false;
}

static int fhir_skipJsonEscape(struct fhir_json_scanner *scanner)
{
    if(scanner->position >= scanner->length)
    {
        return -EBADMSG;
    }

    const char character = scanner->text[scanner->position++];
    if((character != '\0') && (strchr("\"\\/bfnrt", character) != NULL))
    {
        return 0;
    }
    if(character != 'u')
    {
        return -EBADMSG;
    }

    for(size_t digit = 0U; digit < FHIR_JSON_UNICODE_ESCAPE_DIGITS; digit++)
    {
        if(scanner->position >= scanner->length)
        {
            return -EBADMSG;
        }
        const char characterCode = scanner->text[scanner->position++];
        const bool isHexadecimalDigit = (((characterCode >= '0') && (characterCode <= '9')) || ((characterCode >= 'a') && (characterCode <= 'f')) || ((characterCode >= 'A') && (characterCode <= 'F')));
        if(!isHexadecimalDigit)
        {
            return -EBADMSG;
        }
    }

    return 0;
}

static int fhir_readJsonString(struct fhir_json_scanner *scanner, char *destination, size_t capacity)
{
    size_t copiedLength = 0U;
    bool hasOverflowed = false;

    if((destination != NULL) && (capacity > 0U))
    {
        destination[0] = '\0';
    }
    if(!fhir_consumeJsonCharacter(scanner, '"'))
    {
        return -EBADMSG;
    }

    while(scanner->position < scanner->length)
    {
        const unsigned char byte = (unsigned char)scanner->text[scanner->position++];
        if(byte == '"')
        {
            if((destination != NULL) && (capacity > 0U))
            {
                destination[copiedLength] = '\0';
            }
            return hasOverflowed ? -ENOSPC : 0;
        }
        if(byte < FHIR_JSON_FIRST_UNESCAPED_CHARACTER)
        {
            return -EBADMSG;
        }
        if(byte == '\\')
        {
            if((destination != NULL) || (fhir_skipJsonEscape(scanner) != 0))
            {
                return -EBADMSG;
            }
        }
        else if(destination != NULL)
        {
            if((copiedLength + 1U) < capacity)
            {
                destination[copiedLength++] = (char)byte;
            }
            else
            {
                hasOverflowed = true;
            }
        }
    }

    return -EBADMSG;
}

static int fhir_readJsonMemberName(struct fhir_json_scanner *scanner, char *name, size_t capacity)
{
    const int result = fhir_readJsonString(scanner, name, capacity);
    if(result == -EBADMSG)
    {
        return -EBADMSG;
    }
    return fhir_consumeJsonCharacter(scanner, ':') ? result : -EBADMSG;
}

static int fhir_readJsonSeparator(struct fhir_json_scanner *scanner, char closing, bool *isClosed)
{
    *isClosed = fhir_consumeJsonCharacter(scanner, closing);
    if(*isClosed)
    {
        return 0;
    }
    return fhir_consumeJsonCharacter(scanner, ',') ? 0 : -EBADMSG;
}

static int fhir_skipJsonScalar(struct fhir_json_scanner *scanner)
{
    static const char *const literals[] = {"true", "false", "null"};
    const size_t start = scanner->position;

    if(scanner->text[start] == '"')
    {
        return fhir_readJsonString(scanner, NULL, 0U);
    }

    const size_t remaining = scanner->length - start;
    for(size_t index = 0U; index < (sizeof(literals) / sizeof(literals[0])); index++)
    {
        const size_t literalLength = strlen(literals[index]);
        if((remaining >= literalLength) && (memcmp(&scanner->text[start], literals[index], literalLength) == 0))
        {
            scanner->position += literalLength;
            return 0;
        }
    }

    while(scanner->position < scanner->length)
    {
        const char character = scanner->text[scanner->position];
        if((character == '\0') || (strchr("0123456789-+.eE", character) == NULL))
        {
            break;
        }
        scanner->position++;
    }

    return (scanner->position > start) ? 0 : -EBADMSG;
}

static int fhir_enterJsonValue(struct fhir_json_scanner *scanner, char *closings, size_t *depth, bool *expectsValue)
{
    fhir_skipJsonWhitespace(scanner);
    if(scanner->position >= scanner->length)
    {
        return -EBADMSG;
    }

    const char opening = scanner->text[scanner->position];
    if((opening != '{') && (opening != '['))
    {
        *expectsValue = false;
        return fhir_skipJsonScalar(scanner);
    }
    if(*depth >= FHIR_JSON_DEPTH_MAX)
    {
        return -EBADMSG;
    }

    const char closing = (opening == '{') ? '}' : ']';
    scanner->position++;

    if(fhir_consumeJsonCharacter(scanner, closing))
    {
        *expectsValue = false;
        return 0;
    }

    closings[*depth] = closing;
    (*depth)++;

    return (opening == '{') ? fhir_readJsonMemberName(scanner, NULL, 0U) : 0;
}

static int fhir_skipJsonValue(struct fhir_json_scanner *scanner)
{
    char closings[FHIR_JSON_DEPTH_MAX];
    size_t depth = 0U;
    bool expectsValue = true;

    while(expectsValue || (depth > 0U))
    {
        if(expectsValue)
        {
            if(fhir_enterJsonValue(scanner, closings, &depth, &expectsValue) != 0)
            {
                return -EBADMSG;
            }
            continue;
        }

        bool isClosed = false;
        const char closing = closings[depth - 1U];
        if(fhir_readJsonSeparator(scanner, closing, &isClosed) != 0)
        {
            return -EBADMSG;
        }
        if(isClosed)
        {
            depth--;
            continue;
        }
        if((closing == '}') && (fhir_readJsonMemberName(scanner, NULL, 0U) != 0))
        {
            return -EBADMSG;
        }
        expectsValue = true;
    }

    return 0;
}

static int fhir_parseJsonIdentifier(struct fhir_json_scanner *scanner, const char *physicalIdentifier, bool *isPhysicalIdentifier)
{
    char name[sizeof("system")];
    char system[sizeof(FHIR_DEVICE_IDENTIFIER_SYSTEM)];
    char value[FHIR_PHYSICAL_IDENTIFIER_SIZE];
    bool isSystemMatched = false;
    bool isValueMatched = false;

    *isPhysicalIdentifier = false;
    if(!fhir_consumeJsonCharacter(scanner, '{'))
    {
        return -EBADMSG;
    }

    bool isClosed = fhir_consumeJsonCharacter(scanner, '}');
    while(!isClosed)
    {
        const int nameResult = fhir_readJsonMemberName(scanner, name, sizeof(name));
        if(nameResult == -EBADMSG)
        {
            return -EBADMSG;
        }

        int result = 0;
        if((nameResult == 0) && (strcmp(name, "system") == 0))
        {
            result = fhir_readJsonString(scanner, system, sizeof(system));
            isSystemMatched = ((result == 0) && (strcmp(system, FHIR_DEVICE_IDENTIFIER_SYSTEM) == 0));
        }
        else if((nameResult == 0) && (strcmp(name, "value") == 0))
        {
            result = fhir_readJsonString(scanner, value, sizeof(value));
            isValueMatched = ((result == 0) && (strcmp(value, physicalIdentifier) == 0));
        }
        else
        {
            result = fhir_skipJsonValue(scanner);
        }

        /* Too long for this device's identifier: well-formed, but no match. */
        if((result != 0) && (result != -ENOSPC))
        {
            return result;
        }
        if(fhir_readJsonSeparator(scanner, '}', &isClosed) != 0)
        {
            return -EBADMSG;
        }
    }

    *isPhysicalIdentifier = isSystemMatched && isValueMatched;
    return 0;
}

static int fhir_parseJsonIdentifiers(struct fhir_json_scanner *scanner, const char *physicalIdentifier, bool *containsPhysicalIdentifier)
{
    *containsPhysicalIdentifier = false;
    if(!fhir_consumeJsonCharacter(scanner, '['))
    {
        return -EBADMSG;
    }

    bool isClosed = fhir_consumeJsonCharacter(scanner, ']');
    while(!isClosed)
    {
        bool isPhysicalIdentifier = false;
        const int result = fhir_parseJsonIdentifier(scanner, physicalIdentifier, &isPhysicalIdentifier);
        if(result != 0)
        {
            return result;
        }
        *containsPhysicalIdentifier = *containsPhysicalIdentifier || isPhysicalIdentifier;

        if(fhir_readJsonSeparator(scanner, ']', &isClosed) != 0)
        {
            return -EBADMSG;
        }
    }

    return 0;
}

static bool fhir_parseDeviceRepresentation(const char *body, size_t bodyLength, const char *physicalIdentifier, char *serverDeviceId)
{
    struct fhir_json_scanner scanner = {body, bodyLength, 0U};
    char name[sizeof("resourceType")];
    char resourceType[sizeof("Device")] = "";
    bool hasResourceType = false;
    bool hasId = false;
    bool hasIdentifiers = false;
    bool containsPhysicalIdentifier = false;

    serverDeviceId[0] = '\0';
    if(!fhir_consumeJsonCharacter(&scanner, '{'))
    {
        return false;
    }

    bool isClosed = fhir_consumeJsonCharacter(&scanner, '}');
    while(!isClosed)
    {
        const int nameResult = fhir_readJsonMemberName(&scanner, name, sizeof(name));
        if(nameResult == -EBADMSG)
        {
            serverDeviceId[0] = '\0';
            return false;
        }

        int result = 0;
        if(nameResult != 0)
        {
            result = fhir_skipJsonValue(&scanner);
        }
        else if((strcmp(name, "resourceType") == 0) && !hasResourceType)
        {
            result = fhir_readJsonString(&scanner, resourceType, sizeof(resourceType));
            hasResourceType = true;
        }
        else if((strcmp(name, "id") == 0) && !hasId)
        {
            result = fhir_readJsonString(&scanner, serverDeviceId, FHIR_SERVER_DEVICE_ID_SIZE);
            hasId = true;
        }
        else if((strcmp(name, "identifier") == 0) && !hasIdentifiers)
        {
            result = fhir_parseJsonIdentifiers(&scanner, physicalIdentifier, &containsPhysicalIdentifier);
            hasIdentifiers = true;
        }
        else if((strcmp(name, "resourceType") == 0) || (strcmp(name, "id") == 0) || (strcmp(name, "identifier") == 0))
        {
            result = -EBADMSG;
        }
        else
        {
            result = fhir_skipJsonValue(&scanner);
        }

        if((result != 0) || (fhir_readJsonSeparator(&scanner, '}', &isClosed) != 0))
        {
            serverDeviceId[0] = '\0';
            return false;
        }
    }

    fhir_skipJsonWhitespace(&scanner);
    const bool isValid = ((scanner.position == bodyLength) && hasResourceType && (strcmp(resourceType, "Device") == 0) && (!hasId || fhir_isValidServerDeviceId(serverDeviceId)) && (!hasIdentifiers || containsPhysicalIdentifier));
    if(!isValid)
    {
        serverDeviceId[0] = '\0';
    }

    return isValid;
}

static bool fhir_isValidRecordField(const uint8_t *field, size_t fieldSize)
{
    const uint8_t *terminator = memchr(field, 0, fieldSize);
    if(terminator == NULL)
    {
        return false;
    }

    /* Erased flash reads 0xFF, so nonzero padding also exposes a partly written record. */
    for(size_t index = (size_t)(terminator - field) + 1U; index < fieldSize; index++)
    {
        if(field[index] != 0U)
        {
            return false;
        }
    }

    return true;
}

int fhir_buildDeviceRegistration(const char *physicalIdentifier, char *body, size_t capacity, size_t *length)
{
    if(!fhir_prepareOutput(body, capacity, length) || !fhir_isValidPhysicalIdentifier(physicalIdentifier))
    {
        return -EINVAL;
    }

    return fhir_finishFormatted(body, capacity, length, snprintf(body, capacity, "{\"resourceType\":\"Device\",\"identifier\":[{\"system\":\"" FHIR_DEVICE_IDENTIFIER_SYSTEM "\",\"value\":\"%s\"}],\"status\":\"active\"}", physicalIdentifier));
}

int fhir_buildDeviceRegistrationCondition(const char *physicalIdentifier, char *condition, size_t capacity, size_t *length)
{
    if(!fhir_prepareOutput(condition, capacity, length) || !fhir_isValidPhysicalIdentifier(physicalIdentifier))
    {
        return -EINVAL;
    }

    return fhir_finishFormatted(condition, capacity, length, snprintf(condition, capacity, "%s%s", FHIR_DEVICE_REGISTRATION_CONDITION_PREFIX, physicalIdentifier));
}

int fhir_buildObservation(const struct fhir_observation *observation, char *body, size_t capacity, size_t *length)
{
    if(!fhir_prepareOutput(body, capacity, length) || !fhir_isValidObservation(observation))
    {
        return -EINVAL;
    }

    char utcText[sizeof("9999-12-31T23:59:59.999Z")];
    fhir_formatUtcTime(observation->measurementEndUtcSeconds, observation->measurementEndUtcMilliseconds, ":", utcText, sizeof(utcText));

    struct fhir_writer writer;
    fhir_beginWriter(&writer, body, capacity);
    fhir_appendFormat(&writer,
                      "{\"resourceType\":\"Observation\",\"identifier\":[{\"system\":\"" FHIR_MEASUREMENT_IDENTIFIER_SYSTEM "\",\"value\":\"%s:%s\"}],"
                      "\"status\":\"final\",\"category\":" FHIR_VITAL_SIGNS_CATEGORY_JSON ",\"code\":" FHIR_HEART_RATE_CODE_JSON,
                      observation->serverDeviceId,
                      utcText);

    if(observation->patientReference != NULL)
    {
        fhir_appendText(&writer, ",\"subject\":{\"reference\":");
        fhir_appendJsonString(&writer, observation->patientReference);
        fhir_appendText(&writer, "}");
    }

    fhir_appendFormat(&writer, ",\"effectiveDateTime\":\"%s\",\"device\":{\"reference\":\"Device/%s\"}", utcText, observation->serverDeviceId);

    if(observation->kind == FHIR_OBSERVATION_KIND_HEART_RATE)
    {
        if(observation->heartRateDecimalPlaces == 0U)
        {
            fhir_appendFormat(&writer, ",\"valueQuantity\":{\"value\":%lu," FHIR_HEART_RATE_UNIT_JSON "}", (unsigned long)observation->heartRateScaled);
        }
        else
        {
            uint32_t divisor = 1U;
            for(uint8_t place = 0U; place < observation->heartRateDecimalPlaces; place++)
            {
                divisor *= 10U;
            }
            fhir_appendFormat(&writer,
                              ",\"valueQuantity\":{\"value\":%lu.%0*lu," FHIR_HEART_RATE_UNIT_JSON "}",
                              (unsigned long)(observation->heartRateScaled / divisor),
                              (int)observation->heartRateDecimalPlaces,
                              (unsigned long)(observation->heartRateScaled % divisor));
        }
    }
    else
    {
        fhir_appendText(&writer, ",\"dataAbsentReason\":" FHIR_ERROR_ABSENT_REASON_JSON);
    }

    fhir_appendText(&writer, "}");
    return fhir_finishWriter(&writer, length);
}

int fhir_buildObservationCondition(const struct fhir_observation *observation, char *condition, size_t capacity, size_t *length)
{
    if(!fhir_prepareOutput(condition, capacity, length) || !fhir_hasValidMeasurementIdentity(observation))
    {
        return -EINVAL;
    }

    char utcText[sizeof("9999-12-31T23%3A59%3A59.999Z")];
    fhir_formatUtcTime(observation->measurementEndUtcSeconds, observation->measurementEndUtcMilliseconds, "%3A", utcText, sizeof(utcText));

    return fhir_finishFormatted(condition, capacity, length, snprintf(condition, capacity, "%s%s%%3A%s", FHIR_OBSERVATION_CONDITION_PREFIX, observation->serverDeviceId, utcText));
}

int fhir_parseDeviceRegistration(const struct fhir_response *response, const char *baseUrl, const char *physicalIdentifier, char *serverDeviceId, size_t capacity, enum fhir_response_cause *cause)
{
    if((serverDeviceId != NULL) && (capacity > 0U))
    {
        serverDeviceId[0] = '\0';
    }
    if((response == NULL) || (baseUrl == NULL) || (baseUrl[0] == '\0') || (serverDeviceId == NULL) || (capacity < FHIR_SERVER_DEVICE_ID_SIZE) || (cause == NULL) || !fhir_isValidPhysicalIdentifier(physicalIdentifier))
    {
        return -EINVAL;
    }

    const enum fhir_response_cause statusCause = fhir_classifyStatus(response->status);
    if(statusCause != FHIR_RESPONSE_CAUSE_NONE)
    {
        *cause = statusCause;
        return -EBADMSG;
    }

    char locationId[FHIR_SERVER_DEVICE_ID_SIZE] = "";
    char bodyId[FHIR_SERVER_DEVICE_ID_SIZE] = "";
    const bool hasLocation = (response->location != NULL);
    const bool hasBody = ((response->body != NULL) && (response->bodyLength > 0U));

    if((hasLocation && !fhir_parseDeviceLocation(response->location, baseUrl, locationId)) || (hasBody && !fhir_parseDeviceRepresentation(response->body, response->bodyLength, physicalIdentifier, bodyId)))
    {
        *cause = FHIR_RESPONSE_CAUSE_INVALID_REPRESENTATION;
        return -EBADMSG;
    }

    const char *agreedId = (locationId[0] != '\0') ? locationId : bodyId;
    if((agreedId[0] == '\0') || ((bodyId[0] != '\0') && (strcmp(agreedId, bodyId) != 0)))
    {
        *cause = FHIR_RESPONSE_CAUSE_INVALID_REPRESENTATION;
        return -EBADMSG;
    }

    (void)memcpy(serverDeviceId, agreedId, strlen(agreedId) + 1U);
    *cause = FHIR_RESPONSE_CAUSE_NONE;
    return 0;
}

enum fhir_response_cause fhir_classifyStatus(uint16_t status)
{
    if((status == FHIR_HTTP_201_CREATED) || (status == FHIR_HTTP_200_OK))
    {
        return FHIR_RESPONSE_CAUSE_NONE;
    }
    if(status == FHIR_HTTP_412_PRECONDITION_FAILED)
    {
        return FHIR_RESPONSE_CAUSE_MULTIPLE_MATCHES;
    }
    if(status == FHIR_HTTP_501_NOT_IMPLEMENTED)
    {
        return FHIR_RESPONSE_CAUSE_UNSUPPORTED;
    }
    if((status >= FHIR_HTTP_SERVER_ERROR_FIRST) && (status <= FHIR_HTTP_SERVER_ERROR_LAST))
    {
        return FHIR_RESPONSE_CAUSE_SERVER_ERROR;
    }
    return FHIR_RESPONSE_CAUSE_REJECTED;
}

int fhir_encodeRegistrationRecord(const char *baseUrl, const char *physicalIdentifier, const char *serverDeviceId, uint8_t *record, size_t capacity)
{
    if(record != NULL)
    {
        (void)memset(record, 0, capacity);
    }

    const size_t baseUrlLength = (baseUrl != NULL) ? strlen(baseUrl) : 0U;
    if((record == NULL) || (capacity < FHIR_REGISTRATION_RECORD_SIZE) || (baseUrlLength == 0U) || (baseUrlLength > FHIR_BASE_URL_MAX_LENGTH) || !fhir_isValidPhysicalIdentifier(physicalIdentifier) || !fhir_isValidServerDeviceId(serverDeviceId))
    {
        return -EINVAL;
    }

    record[FHIR_RECORD_VERSION_OFFSET] = FHIR_REGISTRATION_RECORD_VERSION;
    (void)memcpy(&record[FHIR_RECORD_BASE_URL_OFFSET], baseUrl, baseUrlLength);
    (void)memcpy(&record[FHIR_RECORD_PHYSICAL_IDENTIFIER_OFFSET], physicalIdentifier, strlen(physicalIdentifier) + 1U);
    (void)memcpy(&record[FHIR_RECORD_SERVER_DEVICE_ID_OFFSET], serverDeviceId, strlen(serverDeviceId) + 1U);
    return 0;
}

int fhir_decodeRegistrationRecord(const uint8_t *record, size_t size, const char *baseUrl, const char *physicalIdentifier, char *serverDeviceId, size_t capacity)
{
    if((serverDeviceId != NULL) && (capacity > 0U))
    {
        serverDeviceId[0] = '\0';
    }
    if((record == NULL) || (serverDeviceId == NULL) || (capacity < FHIR_SERVER_DEVICE_ID_SIZE) || (baseUrl == NULL) || (baseUrl[0] == '\0') || !fhir_isValidPhysicalIdentifier(physicalIdentifier))
    {
        return -EINVAL;
    }
    if((size != FHIR_REGISTRATION_RECORD_SIZE) || (record[FHIR_RECORD_VERSION_OFFSET] != FHIR_REGISTRATION_RECORD_VERSION))
    {
        return -EBADMSG;
    }
    if(!fhir_isValidRecordField(&record[FHIR_RECORD_BASE_URL_OFFSET], FHIR_BASE_URL_SIZE) ||
       !fhir_isValidRecordField(&record[FHIR_RECORD_PHYSICAL_IDENTIFIER_OFFSET], FHIR_PHYSICAL_IDENTIFIER_SIZE) ||
       !fhir_isValidRecordField(&record[FHIR_RECORD_SERVER_DEVICE_ID_OFFSET], FHIR_SERVER_DEVICE_ID_SIZE))
    {
        return -EBADMSG;
    }

    const char *storedBaseUrl = (const char *)&record[FHIR_RECORD_BASE_URL_OFFSET];
    const char *storedPhysicalIdentifier = (const char *)&record[FHIR_RECORD_PHYSICAL_IDENTIFIER_OFFSET];
    const char *storedServerDeviceId = (const char *)&record[FHIR_RECORD_SERVER_DEVICE_ID_OFFSET];

    if((storedBaseUrl[0] == '\0') || !fhir_isValidPhysicalIdentifier(storedPhysicalIdentifier) || !fhir_isValidServerDeviceId(storedServerDeviceId))
    {
        return -EBADMSG;
    }
    if((strcmp(storedBaseUrl, baseUrl) != 0) || (strcmp(storedPhysicalIdentifier, physicalIdentifier) != 0))
    {
        return -ESTALE;
    }

    (void)memcpy(serverDeviceId, storedServerDeviceId, strlen(storedServerDeviceId) + 1U);
    return 0;
}

/** @} */
