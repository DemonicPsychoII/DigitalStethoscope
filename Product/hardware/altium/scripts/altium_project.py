"""Writes DigitalStethoscope.PrjPcb and DigitalStethoscope.OutJob for the Altium project.

The output job is composed from the output definitions Altium Designer 26 ships in
C:/Users/Public/Documents/Altium/AD26 (OutputJobs/ and Examples/), with metric units and
output folders under Product/hardware/releases/rev-<revision>/altium-outputs.

    python altium_project.py
"""

from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ALTIUM = HERE.parent
sys.path.insert(0, str(ALTIUM.parent / "kicad" / "generator"))
import design  # noqa: E402

ALTIUM_SHARED = pathlib.Path("C:/Users/Public/Documents/Altium/AD26")
SHEETS = ["power", "mcu", "audio", "interface", "test"]
OUTPUT_ROOT = rf"..\releases\rev-{design.REVISION}\altium-outputs"
INTERNAL_PLANE_IDS = (16842753, 16842754, 16842755)


def write_lines(path: pathlib.Path, lines: list[str]) -> None:
    """Writes CRLF lines as bytes; text mode on Windows would turn each CRLF into CR CR LF."""
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))


def read_outjob(path: pathlib.Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if "=" in line and not line.startswith("["):
            key, value = line.split("=", 1)
            values.setdefault(key, value)
    return values


def output_block(source: dict[str, str], index: int) -> dict[str, str]:
    """All keys of output number `index` with the number replaced by a placeholder."""
    block = {}
    pattern = re.compile(rf"^(OutputType|OutputName|OutputCategory|OutputDocumentPath|OutputVariantName|OutputDefault|PageOptions|PcbPrintPreferences){index}$|^Configuration{index}_(Name|Item)(\d+)$")
    for key, value in source.items():
        if pattern.match(key):
            block[re.sub(rf"^([A-Za-z]+){index}(_|$)", r"\1#\2", key)] = value
    return block


def find_output(source: dict[str, str], output_type: str) -> dict[str, str]:
    for key, value in source.items():
        match = re.match(r"^OutputType(\d+)$", key)
        if match and value == output_type:
            return output_block(source, int(match.group(1)))
    raise SystemExit(f"output type {output_type} not found")


def metric(item: str) -> str:
    item = item.replace("GerberUnit=Imperial", "GerberUnit=Metric").replace("Units=Imperial", "Units=Metric")
    item = re.sub(r"NumberOfDecimals=\d", "NumberOfDecimals=5", item)
    # The drill formats in millimetres are 4:2 to 4:4; the template's two integer digits end at 99.99999 mm,
    # inside the 114.3 mm board.
    if "Record=DrillView" in item:
        item = re.sub(r"NumberOfUnits=\d", "NumberOfUnits=4", item)
        item = item.replace("NumberOfDecimals=5", "NumberOfDecimals=4")
    item = item.replace("GenerateSeparatePlatedNonPlatedFiles=False", "GenerateSeparatePlatedNonPlatedFiles=True")
    item = item.replace("GenerateDrilledSlotsG85=False", "GenerateDrilledSlotsG85=True")
    # KiCad plots the ring of every plated hole on an inner signal layer, connected or not.
    item = item.replace("IncludeUnconnectedMidLayerPads=False", "IncludeUnconnectedMidLayerPads=True")
    # The Gerber output plots the three internal planes (layer ids of Internal Plane 1 to 3) too.
    planes = ",".join(f"{layer}~1" for layer in INTERNAL_PLANE_IDS)
    item = re.sub(r"(\|Plot\.Set=SerializeLayerHash\.Version~2,ClassName~TLayerToBoolean)((?:,\d+~\d)*)",
                  lambda match: match.group(1) + match.group(2) + ("," + planes if str(INTERNAL_PLANE_IDS[0]) not in match.group(2) else ""),
                  item)
    return item


def placed_parts_only(block: dict[str, str]) -> dict[str, str]:
    """Pick and place without the parts of kind Standard (No BOM): the hand-soldered, unplaced and unassembled parts."""
    key = "Configuration#_Item1"
    value = re.sub(r"\|IncludeStandardNoBOM=\w+", "", block[key])
    return {**block, key: value.replace("|IncludeVariations=", "|IncludeStandardNoBOM=False|IncludeVariations=")}


def write_outjob() -> None:
    fabrication = read_outjob(ALTIUM_SHARED / "OutputJobs" / "Fabrication.OutJob")
    assembly = read_outjob(ALTIUM_SHARED / "OutputJobs" / "Assembly.OutJob")
    sentinel = read_outjob(ALTIUM_SHARED / "Examples" / "Bluetooth Sentinel" / "Fabrication.OutJob")
    media = [("Print Job", "Printer"), ("Documentation", "Publish"), ("Fabrication", "GeneratedFiles"),
             ("Assembly", "GeneratedFiles"), ("Reports", "GeneratedFiles")]
    outputs = [
        (find_output(fabrication, "Gerber"), "Fabrication", True),
        (find_output(fabrication, "NC Drill"), "Fabrication", True),
        (find_output(sentinel, "ODB"), "Fabrication", False),
        (placed_parts_only(find_output(assembly, "Pick Place")), "Assembly", False),
        (find_output(assembly, "BOM_PartType"), "Assembly", False),
        (find_output(assembly, "Schematic Print"), "Documentation", False),
        (find_output(assembly, "Assembly"), "Documentation", False),
        (find_output(fabrication, "Design Rules Check"), "Reports", False),
    ]
    lines = ["[OutputJobFile]", "Version=1.0", "Caption=DigitalStethoscope main board", "Description=Fabrication, assembly and documentation outputs for JLCPCB",
             "VaultGUID=", "ItemGUID=", "ItemHRID=", "RevisionGUID=", "RevisionId=", "VaultHRID=", "AutoItemHRID=", "NextRevId=",
             "FolderGUID=", "LifeCycleDefinitionGUID=", "RevisionNamingSchemeGUID=", "", "[OutputGroup1]", "Name=", "Description=",
             "TargetOutputMedium=Fabrication", "VariantName=[No Variations]", "VariantScope=0", "CurrentConfigurationName=",
             "TargetPrinter=", "PrinterOptions=Record=PrinterOptions|Copies=1|Duplex=1|TrueTypeOptions=3|Collate=1|PrintJobKind=1|PrintWhat=1"]
    for number, (name, kind) in enumerate(media, start=1):
        lines.append(f"OutputMedium{number}={name}")
        lines.append(f"OutputMedium{number}_Type={kind}")
        if kind == "Printer":
            lines.append(f"OutputMedium{number}_Printer=")
            lines.append(f"OutputMedium{number}_PrinterOptions=Record=PrinterOptions|Copies=1|Duplex=1|TrueTypeOptions=3|Collate=1|PrintJobKind=1|PrintWhat=1")
    order = {name: 0 for name, _ in media}
    for number, (block, medium, make_metric) in enumerate(outputs, start=1):
        for key, value in block.items():
            if key.startswith("Configuration#") and make_metric:
                value = metric(value)
            lines.append(key.replace("#", str(number)) + "=" + value)
        lines.append(f"OutputEnabled{number}=1")
        order[medium] += 1
        for medium_number, (name, _) in enumerate(media, start=1):
            lines.append(f"OutputEnabled{number}_OutputMedium{medium_number}={order[medium] if name == medium else 0}")
    lines += ["", "[PublishSettings]"]
    lines += [f"OutputFilePath2={OUTPUT_ROOT}\\DigitalStethoscope-documentation.pdf", "ReleaseManaged2=0",
              f"OutputBasePath2={OUTPUT_ROOT}", "OutputPathMedia2=", "OutputPathMediaValue2=", "OutputPathOutputer2=",
              "OutputPathOutputerPrefix2=", "OutputPathOutputerValue2=", "OutputFileName2=DigitalStethoscope-documentation.pdf",
              "OutputFileNameMulti2=", "UseOutputNameForMulti2=0", "OutputFileNameSpecial2=", "OpenOutput2=0", "PromptOverwrite2=0",
              "PublishMethod2=0", "ZoomLevel2=50", "FitSCHPrintSizeToDoc2=1", "FitPCBPrintSizeToDoc2=1", "GenerateNetsInfo2=1",
              "MarkPins2=1", "MarkNetLabels2=1", "MarkPortsId2=1", "GenerateTOC2=1", "ShowComponentParameters2=1",
              "GlobalBookmarks2=0", "PDFACompliance2=Disabled", "PDFVersion2=Default"]
    lines += ["", "[GeneratedFilesSettings]"]
    for number, folder in ((3, "Fabrication"), (4, "Assembly"), (5, "Reports")):
        lines += [f"RelativeOutputPath{number}={OUTPUT_ROOT}\\{folder}\\", f"OpenOutputs{number}=0", f"AddToProject{number}=0",
                  f"TimestampFolder{number}=0", f"UseOutputName{number}=0", f"OpenODBOutput{number}=0", f"OpenGerberOutput{number}=0",
                  f"OpenNCDrillOutput{number}=0", f"OpenIPCOutput{number}=0", f"EnableReload{number}=0"]
    write_lines(ALTIUM / "DigitalStethoscope.OutJob", lines)


def write_project() -> None:
    documents = [f"{sheet}.SchDoc" for sheet in SHEETS] + ["DigitalStethoscope.PcbDoc", "DigitalStethoscope.SchLib",
                                                        "DigitalStethoscope.PcbLib", "DigitalStethoscope.OutJob"]
    lines = ["[Design]", "Version=1.0", "HierarchyMode=0", "ChannelRoomNamingStyle=0", "ReleasesFolder=", "OpenOutputs=0",
             "ArchiveProject=0", "TimestampOutput=0", "SeparateFolders=0", "TemplateLocationPath=", "PinSwapBy_Netlabel=1",
             "PinSwapBy_Pin=1", "AllowPortNetNames=0", "AllowSheetEntryNetNames=1", "AppendSheetNumberToLocalNets=0",
             "NetlistSinglePinNets=0", "DefaultConfiguration=", "UserID=0xFFFFFFFF", "DefaultPcbProtel=1", "DefaultPcbPcad=0",
             "ReorderDocumentsOnCompile=1", "NameNetsHierarchically=0", "PowerPortNamesTakePriority=0", "PushECOToAnnotationFile=1",
             "OutputPath=Project Outputs for DigitalStethoscope", "LogFolderPath=", "ManagedProjectGUID=", "IncludeDesignInRelease=0", "",
             "[Preferences]", "PrefsVaultGUID=", "PrefsRevisionGUID=", ""]
    for number, document in enumerate(documents, start=1):
        lines += [f"[Document{number}]", f"DocumentPath={document}", "AnnotationEnabled=1", "AnnotateStartValue=1",
                  "AnnotationIndexControlEnabled=0", "AnnotateSuffix=", "AnnotateScope=All", "AnnotateOrder=-1",
                  "DoLibraryUpdate=1", "DoDatabaseUpdate=1", "ClassGenCCAutoEnabled=1", "ClassGenCCAutoRoomEnabled=0",
                  "ClassGenNCAutoScope=None", "DItemRevisionGUID=", "GenerateClassCluster=0", "DocumentUniqueId=", ""]
    lines += ["[Parameter1]", "Name=Revision", f"Value={design.REVISION}", "", "[Parameter2]", "Name=Board",
              f"Value={design.BOARD_NAME}", ""]
    write_lines(ALTIUM / "DigitalStethoscope.PrjPcb", lines)


if __name__ == "__main__":
    write_project()
    write_outjob()
    print("written")
