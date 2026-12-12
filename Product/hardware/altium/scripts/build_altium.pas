{ Builds the DigitalStethoscope Altium project from the exchange file written by
  Product/hardware/kicad/generator/altium_export.py.

  Run from a command line (Altium Designer must not be running):
    X2.EXE -RScriptingSystem:RunScriptFile(FileName=<this file>|ProcName=Run)

  The script reads build_settings.txt next to the exchange file (one key=value per line: Data, Output,
  Project, Log, Done, Stage, DrcRuleKinds, Verification) and writes the libraries, the schematics and the PCB,
  then compiles the project, writes the compiled netlist, runs the output job and writes the marker file Done.
  The stage 'verify' opens the PCB, writes its layer stack, rules, keep-outs and locked copper to the file
  Verification and tests each rule with probe copper that it removes again; 'drc' runs the output job's
  Reports medium, which holds the design rule check. }

Var
  Log : TStringList;
  Settings : TStringList;
  Data : TStringList;
  Fields : TStringList;
  Ox, Oy : TCoord;
  NetNames : TStringList;
  NetObjects : TInterfaceList;
  CompNames : TStringList;
  CompObjects : TInterfaceList;
  PendingComp : IPCB_Component;
  PendingLine : String;
  ModelFolder : String;
  SignalLayers : TStringList;
  PlaneLayers : TStringList;
  SplitNets : TStringList;
  SplitBoxes : TStringList;
  Report : TStringList;
  Probes : TInterfaceList;

Procedure L(S : String);
Begin
  Log.Add(S);
  If Settings.Values['Trace'] = '1' Then Log.SaveToFile(Settings.Values['Log']);
End;

Procedure FlushLog;
Begin
  Log.SaveToFile(Settings.Values['Log']);
End;

Function F(I : Integer) : String;
Begin
  If I < Fields.Count Then Result := Fields[I] Else Result := '';
End;

Function NI(I : Integer) : Integer;
Begin
  Result := StrToInt(F(I));
End;

Function CC(I : Integer) : TCoord;
Begin
  Result := Round(StrToInt(F(I)) * 0.3937007874);
End;

Function AA(I : Integer) : Double;
Begin
  Result := StrToInt(F(I)) / 1000.0;
End;

Procedure Split(Line : String);
Begin
  Fields.Clear;
  Fields.Delimiter := '|';
  Fields.StrictDelimiter := True;
  Fields.DelimitedText := Line;
End;

Function NmToCoord(Text : String) : TCoord;
Begin
  Result := Round(StrToInt(Text) * 0.3937007874);
End;

Function LayerOf(Name : String) : TLayer;
Begin
  Result := eNoLayer;
  If Name = 'TOP' Then Result := eTopLayer
  Else If Name = 'BOTTOM' Then Result := eBottomLayer
  Else If Name = 'MID1' Then Result := eMidLayer1
  Else If Name = 'MID2' Then Result := eMidLayer2
  Else If Name = 'MID3' Then Result := eMidLayer3
  Else If Name = 'MID4' Then Result := eMidLayer4
  Else If Name = 'PLANE1' Then Result := eInternalPlane1
  Else If Name = 'PLANE2' Then Result := eInternalPlane2
  Else If Name = 'PLANE3' Then Result := eInternalPlane3
  Else If Name = 'PLANE4' Then Result := eInternalPlane4
  Else If Name = 'TOPOVERLAY' Then Result := eTopOverlay
  Else If Name = 'BOTTOMOVERLAY' Then Result := eBottomOverlay
  Else If Name = 'TOPPASTE' Then Result := eTopPaste
  Else If Name = 'BOTTOMPASTE' Then Result := eBottomPaste
  Else If Name = 'TOPSOLDER' Then Result := eTopSolder
  Else If Name = 'BOTTOMSOLDER' Then Result := eBottomSolder
  Else If Name = 'MECH13' Then Result := eMechanical13
  Else If Name = 'MECH14' Then Result := eMechanical14
  Else If Name = 'MECH15' Then Result := eMechanical15
  Else If Name = 'MECH16' Then Result := eMechanical16
  Else If Name = 'OUTLINE' Then Result := eMechanical1
  Else If Name = 'MULTI' Then Result := eMultiLayer
  Else L('unknown layer ' + Name);
End;

Function IsPlaneName(Name : String) : Boolean;
Begin
  Result := Copy(Name, 1, 5) = 'PLANE';
End;

Function FindNet(Board : IPCB_Board; Name : String) : IPCB_Net;
Var
  Index : Integer;
  Net : IPCB_Net;
Begin
  Result := Nil;
  If Name = '' Then Exit;
  Index := NetNames.IndexOf(Name);
  If Index >= 0 Then
  Begin
    Result := NetObjects[Index];
    Exit;
  End;
  Net := PCBServer.PCBObjectFactory(eNetObject, eNoDimension, eCreate_Default);
  Net.Name := Name;
  Board.AddPCBObject(Net);
  NetNames.Add(Name);
  NetObjects.Add(Net);
  Result := Net;
End;

{ Fields from Start: number, x, y, rotation, shape, size x, size y, corner %, layer, hole shape,
  hole width, hole length, slot rotation, plated, paste, mask, paste expansion, mask expansion;
  ApplyPadMasks sets the expansions once the pad has its owner. }
Function MakePad(Start : Integer; DX, DY : TCoord) : IPCB_Pad;
Var
  Pad : IPCB_Pad;
  Shape : TShape;
  Kind, LayerName : String;
Begin
  Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
  Pad.Name := F(Start);
  Pad.X := DX + CC(Start + 1);
  Pad.Y := DY + CC(Start + 2);
  Kind := F(Start + 4);
  If Kind = 'RECT' Then Shape := eRectangular
  Else If Kind = 'RRECT' Then Shape := eRoundedRectangular
  Else Shape := eRounded;
  Pad.TopShape := Shape; Pad.MidShape := Shape; Pad.BotShape := Shape;
  Pad.TopXSize := CC(Start + 5); Pad.TopYSize := CC(Start + 6);
  Pad.MidXSize := CC(Start + 5); Pad.MidYSize := CC(Start + 6);
  Pad.BotXSize := CC(Start + 5); Pad.BotYSize := CC(Start + 6);
  LayerName := F(Start + 8);
  If LayerName = 'MULTI' Then
  Begin
    Pad.Layer := eMultiLayer;
    Pad.HoleSize := CC(Start + 10);
    If F(Start + 9) = 'SLOT' Then
    Begin
      Pad.HoleType := eSlotHole;
      Pad.HoleWidth := CC(Start + 11);
      Pad.HoleRotation := AA(Start + 12);
    End;
    Pad.Plated := F(Start + 13) = '1';
  End
  Else
  Begin
    Pad.Layer := LayerOf(LayerName);
    Pad.HoleSize := 0;
  End;
  Pad.Rotation := AA(Start + 3);
  If Kind = 'RRECT' Then
  Begin
    Try
      Pad.SetState_StackCRPctOnLayer(eTopLayer, NI(Start + 7));
      Pad.SetState_StackCRPctOnLayer(eBottomLayer, NI(Start + 7));
    Except
    End;
  End;
  Result := Pad;
End;

Procedure ApplyPadMasks(Pad : IPCB_Pad; Start : Integer);
{ Paste and solder mask expansion of a pad from its record, in the pad cache. A pad without paste gets an
  expansion that closes its paste opening; a pad without mask is tented. }
Var
  PadCache : TPadCache;
  Closed : TCoord;
Begin
  Try
    PadCache := Pad.Cache;
    PadCache.PasteMaskExpansionValid := eCacheManual;
    If F(Start + 14) = '1' Then PadCache.PasteMaskExpansion := CC(Start + 16)
    Else
    Begin
      Closed := Pad.TopXSize;
      If Pad.TopYSize > Closed Then Closed := Pad.TopYSize;
      PadCache.PasteMaskExpansion := -Closed;
    End;
    PadCache.SolderMaskExpansionValid := eCacheManual;
    PadCache.SolderMaskExpansion := CC(Start + 17);
    Pad.Cache := PadCache;
    If F(Start + 15) <> '1' Then
    Begin
      Pad.IsTenting_Top := True;
      Pad.IsTenting_Bottom := True;
    End;
  Except
    L('pad masks ' + Pad.Name + ': ' + ExceptionMessage);
  End;
End;

Procedure RegisterPrimitive(Board : IPCB_Board; Obj : IPCB_Primitive);
Begin
  Try
    PCBServer.SendMessageToRobots(Board.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, Obj.I_ObjectAddress);
  Except
  End;
End;

Function AddTrack(Owner : IPCB_Group; Board : IPCB_Board; LayerName : String; X1, Y1, X2, Y2, W : TCoord; NetName : String) : IPCB_Track;
Var
  Track : IPCB_Track;
Begin
  Track := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
  Track.X1 := X1; Track.Y1 := Y1; Track.X2 := X2; Track.Y2 := Y2;
  Track.Width := W;
  Track.Layer := LayerOf(LayerName);
  If NetName <> '' Then Track.Net := FindNet(Board, NetName);
  If Owner = Nil Then Board.AddPCBObject(Track) Else Begin Owner.AddPCBObject(Track); RegisterPrimitive(Board, Track); End;
  Result := Track;
End;

Function AddArc(Owner : IPCB_Group; Board : IPCB_Board; LayerName : String; CX, CY, R : TCoord; A1, A2 : Double; W : TCoord; NetName : String) : IPCB_Arc;
Var
  Arc : IPCB_Arc;
Begin
  Arc := PCBServer.PCBObjectFactory(eArcObject, eNoDimension, eCreate_Default);
  Arc.XCenter := CX; Arc.YCenter := CY; Arc.Radius := R;
  Arc.StartAngle := A1; Arc.EndAngle := A2;
  Arc.LineWidth := W;
  Arc.Layer := LayerOf(LayerName);
  If NetName <> '' Then Arc.Net := FindNet(Board, NetName);
  If Owner = Nil Then Board.AddPCBObject(Arc) Else Begin Owner.AddPCBObject(Arc); RegisterPrimitive(Board, Arc); End;
  Result := Arc;
End;

Function MakeRegion(Start : Integer; DX, DY : TCoord) : IPCB_Region;
Var
  Region : IPCB_Region;
  Contour : IPCB_Contour;
  Count, I : Integer;
Begin
  Region := PCBServer.PCBObjectFactory(eRegionObject, eNoDimension, eCreate_Default);
  Contour := PCBServer.PCBContourFactory;
  Count := NI(Start);
  For I := 0 To Count - 1 Do
    Contour.AddPoint(DX + CC(Start + 1 + 2 * I), DY + CC(Start + 2 + 2 * I));
  Region.SetOutlineContour(Contour);
  Result := Region;
End;

Procedure AddBody(Owner : IPCB_Component; FileName : String; RotX, RotY, RotZ : Double; OffX, OffY, OffZ : TCoord; Bottom : Boolean; CX, CY : TCoord);
Var
  Body : IPCB_ComponentBody;
  Model : IPCB_Model;
Begin
  Body := PCBServer.PCBObjectFactory(eComponentBodyObject, eNoDimension, eCreate_Default);
  Model := Body.ModelFactory_FromFilename(ModelFolder + FileName, False);
  If Model = Nil Then
  Begin
    L('model missing ' + FileName);
    Exit;
  End;
  Body.SetState_FromModel;
  If Bottom Then
  Begin
    Model.SetState(RotX + 180, RotY, RotZ, -MMsToCoord(1.6) - OffZ);
    Body.Layer := eMechanical14;
    Try Body.BodyProjection := eBoardSide_Bottom; Except End;
  End
  Else
  Begin
    Model.SetState(RotX, RotY, RotZ, OffZ);
    Body.Layer := eMechanical13;
  End;
  Body.Model := Model;
  Body.MoveByXY(CX + OffX, CY + OffY);
  Owner.AddPCBObject(Body);
  Try
    PCBServer.SendMessageToRobots(PCBServer.GetCurrentPCBBoard.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, Body.I_ObjectAddress);
  Except
  End;
End;

Function SetBoardOutline(Board : IPCB_Board; Start : Integer) : Boolean;
Var
  Count, I, Base : Integer;
  Segment : TPolySegment;
Begin
  Result := False;
  Count := NI(Start);
  Board.BoardOutline.PointCount := Count;
  For I := 0 To Count - 1 Do
  Begin
    Base := Start + 1 + 8 * I;
    Segment := TPolySegment;
    If F(Base) = 'A' Then Segment.Kind := ePolySegmentArc Else Segment.Kind := ePolySegmentLine;
    Segment.vx := Ox + CC(Base + 1);
    Segment.vy := Oy + CC(Base + 2);
    Segment.cx := Ox + CC(Base + 3);
    Segment.cy := Oy + CC(Base + 4);
    Segment.Radius := CC(Base + 5);
    Segment.Angle1 := AA(Base + 6);
    Segment.Angle2 := AA(Base + 7);
    Board.BoardOutline.Segments[I] := Segment;
  End;
  Board.BoardOutline.Invalidate;
  Board.BoardOutline.Rebuild;
  Board.BoardOutline.Validate;
  Try Board.UpdateBoardOutline; Except Try Board.UdateBoardOutline; Except L('no UpdateBoardOutline'); End; End;
  Result := Board.BoardOutline.PointCount = Count;
  L('outline points now ' + IntToStr(Board.BoardOutline.PointCount) + ', first vx ' + IntToStr(Board.BoardOutline.Segments[0].vx));
End;

Function MakePolygon(Board : IPCB_Board; Start : Integer) : Boolean;
Var
  Poly : IPCB_Polygon;
  Count, I : Integer;
  Segment : TPolySegment;
Begin
  Result := False;
  Poly := PCBServer.PCBObjectFactory(ePolyObject, eNoDimension, eCreate_Default);
  Poly.Layer := LayerOf(F(Start));
  Poly.Net := FindNet(Board, F(Start + 1));
  Poly.PolyHatchStyle := ePolySolid;
  Poly.PourOver := ePolygonPourOver_SameNet;
  Poly.RemoveDead := True;
  Try Poly.PourIndex := NI(Start + 2); Except End;
  Count := NI(Start + 3);
  Poly.PointCount := Count;
  For I := 0 To Count - 1 Do
  Begin
    Segment := TPolySegment;
    Segment.Kind := ePolySegmentLine;
    Segment.vx := Ox + CC(Start + 4 + 2 * I);
    Segment.vy := Oy + CC(Start + 5 + 2 * I);
    Poly.Segments[I] := Segment;
  End;
  Board.AddPCBObject(Poly);
  Poly.Rebuild;
  Result := True;
End;

Function DoSave(Doc : IServerDocument; Path, Kind : String) : Boolean;
Begin
  Try
    Doc.SetFileName(Path);
    Doc.DoFileSave('');
  Except
    L('DoFileSave failed for ' + Path + ': ' + ExceptionMessage);
  End;
  If Not FileExists(Path) Then
  Begin
    Try
      Doc.DoSafeChangeFileNameAndSave(Path, Kind);
    Except
      L('DoSafeChangeFileNameAndSave failed for ' + Path);
    End;
  End;
  Result := FileExists(Path);
  L('save ' + Path + ' -> ' + BoolToStr(Result, True));
End;

Procedure SetDistance(Rule : IPCB_Rule; N : String; Value : TCoord);
{ Each rule interface names its distance differently; AD26 uses these names. }
Begin
  Try
    If N = 'SilkToSolderMaskClearance' Then Rule.SilkToMaskGap := Value
    Else If N = 'SilkToSilkClearance' Then Rule.SilkToSilkClearance := Value
    Else If N = 'MinimumSolderMaskSliver' Then Rule.MinSolderMaskSliver := Value
    Else If N = 'SolderMaskExpansion' Then Rule.Expansion := Value;
    L(N + ' set: ' + Rule.Descriptor);
  Except
    L(N + ': ' + ExceptionMessage);
  End;
End;

Procedure AddRule(Board : IPCB_Board; Rule : IPCB_Rule);
Begin
  Board.AddPCBObject(Rule);
  L('rule added ' + Rule.Name + ': ' + Rule.Descriptor);
End;

Procedure AddMicrophoneRules(Board : IPCB_Board);
{ TDK's ICS-43434 land pattern: the ring land and its mask opening end 0.11 mm from the sound hole. }
Var
  Rule : IPCB_Rule;
Begin
  Try
    Rule := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver);
    Rule.Name := 'MicrophoneLandPattern';
    Rule.Scope1Expression := 'InComponent(''U10'')';
    Rule.Scope2Expression := 'All';
    Rule.MinSolderMaskSliver := MMsToCoord(0.05);
    AddRule(Board, Rule);
  Except
    L('rule MicrophoneLandPattern: ' + ExceptionMessage);
  End;
End;

Procedure RepourPolygons(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  Poly : IPCB_Polygon;
  Count : Integer;
Begin
  Count := 0;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(ePolyObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Poly := Iterator.FirstPCBObject;
  While Poly <> Nil Do
  Begin
    Poly.Rebuild;
    Count := Count + 1;
    Poly := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
  L('polygons repoured ' + IntToStr(Count));
End;

Procedure TryRule(Rule : IPCB_Rule; Name : String);
{ Default rules that the exchange file does not replace: silkscreen, solder mask, plane clearance, and the
  plane and polygon connection, which is direct as the KiCad zones connect pads and vias solidly. }
Var
  N : String;
Begin
  N := Rule.Name;
  If N = 'SilkToSolderMaskClearance' Then SetDistance(Rule, N, MMsToCoord(0.15))
  Else If N = 'SilkToSilkClearance' Then SetDistance(Rule, N, MMsToCoord(0.1))
  Else If N = 'MinimumSolderMaskSliver' Then
  Begin
    SetDistance(Rule, N, MMsToCoord(0.1));
    Try Rule.Scope1Expression := 'Not InComponent(''U10'')'; Except L(N + ' scope: ' + ExceptionMessage); End;
  End
  Else If N = 'SolderMaskExpansion' Then SetDistance(Rule, N, 0)
  Else If N = 'PlaneClearance' Then Begin Try Rule.Clearance := MMsToCoord(0.25); Except L('plane clearance: ' + ExceptionMessage); End; End
  Else If N = 'PlaneConnect' Then
  Begin
    Try Rule.PlaneConnectStyle := eDirectConnectToPlane; L('plane connect direct'); Except L('plane connect: ' + ExceptionMessage); End;
  End
  Else If N = 'PolygonConnect' Then
  Begin
    Try Rule.ConnectStyle := eDirectConnectToPlane; L('polygon connect direct'); Except L('polygon connect: ' + ExceptionMessage); End;
  End;
End;

Function ReplacedRuleKind(Kind : Integer) : Boolean;
{ Rule kinds that the RULE records of the exchange file define completely. }
Begin
  Result := (Kind = eRule_Clearance) Or (Kind = eRule_MaxMinWidth) Or (Kind = eRule_RoutingViaStyle)
    Or (Kind = eRule_MaxMinHoleSize) Or (Kind = eRule_HoleToHoleClearance) Or (Kind = eRule_MinimumAnnularRing)
    Or (Kind = eRule_BoardOutlineClearance);
End;

Procedure ConfigureRules(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  Rule : IPCB_Rule;
  Replaced : TInterfaceList;
  I : Integer;
Begin
  Replaced := TInterfaceList.Create;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eRuleObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Rule := Iterator.FirstPCBObject;
  While Rule <> Nil Do
  Begin
    If ReplacedRuleKind(Rule.RuleKind) Then Replaced.Add(Rule) Else TryRule(Rule, Rule.Name);
    Rule := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
  For I := 0 To Replaced.Count - 1 Do
  Begin
    Rule := Replaced[I];
    L('default rule removed ' + Rule.Name);
    Board.RemovePCBObject(Rule);
  End;
End;

Function MilText(Value : TCoord) : String;
{ Altium's parameter text for a length, independent of the decimal separator of the locale. }
Var
  Fraction : String;
Begin
  Fraction := IntToStr(Value Mod 10000);
  While Length(Fraction) < 4 Do Fraction := '0' + Fraction;
  Result := IntToStr(Value Div 10000) + '.' + Fraction + 'mil';
End;

Function HoleClearances(Value : TCoord) : String;
{ The rows of a clearance rule's object matrix that hold the distance of copper to a drilled hole. }
Var
  Kinds : TStringList;
  I : Integer;
Begin
  Kinds := TStringList.Create;
  Kinds.DelimitedText := 'Arc,Track,SMDPad,THPad,Via,Fill,Poly,Region,Text';
  Result := '';
  For I := 0 To Kinds.Count - 1 Do
  Begin
    If Result <> '' Then Result := Result + ';';
    Result := Result + 'ClearanceObj_' + Kinds[I] + '-ClearanceObj_Hole:' + IntToStr(Value);
  End;
End;

Function FindRuleByName(Board : IPCB_Board; Name : String) : IPCB_Rule;
Var
  Iterator : IPCB_BoardIterator;
  Rule : IPCB_Rule;
Begin
  Result := Nil;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eRuleObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Rule := Iterator.FirstPCBObject;
  While Rule <> Nil Do
  Begin
    If Rule.Name = Name Then Result := Rule;
    Rule := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
End;

Procedure SetWidths(Rule : IPCB_Rule; Minimum, Preferred, Maximum : TCoord);
{ On every signal layer; the maximum comes first, so that a minimum above the default maximum is kept. }
Var
  I : Integer;
  Layer : TLayer;
Begin
  For I := 0 To SignalLayers.Count - 1 Do
  Begin
    Layer := LayerOf(SignalLayers[I]);
    Rule.MaxWidth[Layer] := Maximum;
    Rule.FavoredWidth[Layer] := Preferred;
    Rule.MinWidth[Layer] := Minimum;
  End;
End;

Procedure AddExchangeRules(Board : IPCB_Board);
{ RULE records: kind, name, scope 1, scope 2, values in nm (key=value;...). Within a kind the records come in
  priority order. Altium gives a newly added rule the highest priority of its kind and does not take a priority
  set by script, so the records are added from the last to the first. The rule kinds go to the file
  DrcRuleKinds, the rule sets of Altium's online and batch DRC. }
Var
  I : Integer;
  Rule : IPCB_Rule;
  Values, Kinds, Seen : TStringList;
  Kind, Exempt : String;
Begin
  Kinds := TStringList.Create;
  Seen := TStringList.Create;
  Values := TStringList.Create;
  Values.Delimiter := ';';
  Values.StrictDelimiter := True;
  For I := Data.Count - 1 DownTo 0 Do
  Begin
    If Copy(Data[I], 1, 5) <> 'RULE|' Then Continue;
    Split(Data[I]);
    Kind := F(1);
    Values.DelimitedText := F(5);
    Rule := Nil;
    Try
      If (Kind = 'SHORTCIRCUIT') Or (Kind = 'UNROUTEDNET') Then
        Rule := FindRuleByName(Board, F(2))
      Else
      Begin
        If Kind = 'CLEARANCE' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_Clearance);
          If Values.Values['footprint_pads_exempt'] = '1' Then Exempt := 'TRUE' Else Exempt := 'FALSE';
          Rule.Import_FromParameters('IGNOREPADTOPADCLEARANCEINFOOTPRINT=' + Exempt + '|OBJECTCLEARANCES='
            + HoleClearances(NmToCoord(Values.Values['hole'])));
          Rule.Gap := NmToCoord(Values.Values['gap']);
        End
        Else If Kind = 'WIDTH' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth);
          SetWidths(Rule, NmToCoord(Values.Values['minimum']), NmToCoord(Values.Values['preferred']), NmToCoord(Values.Values['maximum']));
        End
        Else If Kind = 'VIA' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_RoutingViaStyle);
          Rule.MaxWidth := NmToCoord(Values.Values['maximum']);
          Rule.PreferedWidth := NmToCoord(Values.Values['preferred']);
          Rule.MinWidth := NmToCoord(Values.Values['minimum']);
          Rule.MaxHoleWidth := NmToCoord(Values.Values['hole_maximum']);
          Rule.PreferedHoleWidth := NmToCoord(Values.Values['hole_preferred']);
          Rule.MinHoleWidth := NmToCoord(Values.Values['hole_minimum']);
        End
        Else If Kind = 'HOLESIZE' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_MaxMinHoleSize);
          Rule.MaxLimit := NmToCoord(Values.Values['maximum']);
          Rule.MinLimit := NmToCoord(Values.Values['minimum']);
        End
        Else If Kind = 'ANNULARRING' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_MinimumAnnularRing);
          Rule.Minimum := NmToCoord(Values.Values['minimum']);
        End
        Else If Kind = 'HOLETOHOLE' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_HoleToHoleClearance);
          Rule.Gap := NmToCoord(Values.Values['gap']);
        End
        Else If Kind = 'POLYGONCONNECT' Then
        Begin
          Rule := PCBServer.PCBRuleFactory(eRule_PolygonConnectStyle);
          Try
            Rule.ConnectStyle := eReliefConnectToPlane;
            Rule.ReliefConductorWidth := NmToCoord(Values.Values['width']);
            Rule.ReliefAirGap := NmToCoord(Values.Values['gap']);
            Rule.ReliefEntries := StrToInt(Values.Values['entries']);
          Except
            L('polygon connect relief ' + F(2) + ': ' + ExceptionMessage);
          End;
        End
        Else If Kind = 'OUTLINE' Then
        Begin
          { The gap goes in through the rule's parameters; Altium's descriptor of this rule shows 0 mil regardless. }
          Rule := PCBServer.PCBRuleFactory(eRule_BoardOutlineClearance);
          Rule.Import_FromParameters('GAP=' + MilText(NmToCoord(Values.Values['gap'])) + '|GENERICCLEARANCE='
            + MilText(NmToCoord(Values.Values['gap'])));
          Rule.Gap := NmToCoord(Values.Values['gap']);
        End
        Else
          L('rule kind unknown: ' + Kind);
        If Rule <> Nil Then
        Begin
          Rule.Name := F(2);
          Rule.Scope1Expression := F(3);
          Try Rule.Scope2Expression := F(4); Except End;
          Board.AddPCBObject(Rule);
        End;
      End;
      If Rule = Nil Then L('rule missing ' + F(2))
      Else
      Begin
        If Seen.IndexOf(IntToStr(Rule.RuleKind)) < 0 Then Seen.Add(IntToStr(Rule.RuleKind));
        Kinds.Add(F(1) + '=' + F(2));
      End;
    Except
      L('rule ' + F(2) + ': ' + ExceptionMessage);
    End;
  End;
  For I := Kinds.Count - 1 DownTo 0 Do
  Begin
    Rule := FindRuleByName(Board, Kinds.ValueFromIndex[I]);
    L('rule ' + Rule.Name + ' priority ' + IntToStr(Rule.Priority) + ': ' + Rule.Descriptor);
  End;
  Seen.SaveToFile(Settings.Values['DrcRuleKinds']);
End;

Procedure ConfigureLayers(Board : IPCB_Board);
{ LAYER records give the copper layers from the top: Altium name, display name, plane net, plane pull-back in
  nm. InsertLayer puts
  mid layers right under the top layer and planes under them, so each inner layer is then moved under the
  layer of the record before it. A plane layer carries its net. }
Var
  I : Integer;
  Layer : TLayer;
  LayerObject, Previous : Variant;
Begin
  SignalLayers.Clear;
  PlaneLayers.Clear;
  For I := 0 To Data.Count - 1 Do
  Begin
    If Copy(Data[I], 1, 6) <> 'LAYER|' Then Continue;
    Split(Data[I]);
    Layer := LayerOf(F(1));
    If (F(1) <> 'TOP') And (F(1) <> 'BOTTOM') Then Board.LayerStack_V7.InsertLayer(Layer);
  End;
  Previous := Null;
  For I := 0 To Data.Count - 1 Do
  Begin
    If Copy(Data[I], 1, 6) <> 'LAYER|' Then Continue;
    Split(Data[I]);
    Layer := LayerOf(F(1));
    Try
      LayerObject := Board.LayerStack_V7.LayerObject_V7[Layer];
      If (F(1) <> 'TOP') And (F(1) <> 'BOTTOM') Then
      Begin
        Board.LayerStack_V7.RemoveFromStack(LayerObject);
        Board.LayerStack_V7.InsertInStackBelow(Previous, LayerObject);
      End;
      Previous := LayerObject;
      LayerObject.Name := F(2);
      If F(3) <> '' Then
      Begin
        LayerObject.NetName := F(3);
        Try LayerObject.PullBackDistance := CC(4); Except L('pull-back ' + F(1) + ': ' + ExceptionMessage); End;
        PlaneLayers.Add(F(1) + '=' + F(3));
      End
      Else
        SignalLayers.Add(F(1));
      L('layer ' + F(1) + ' ' + F(2) + ' net ' + F(3));
    Except
      L('layer ' + F(1) + ': ' + ExceptionMessage);
    End;
  End;
End;

Procedure AddSplitLines(Board : IPCB_Board);
{ SPLIT record (plane layer, net, count, points): a closed split line on the plane encloses the region of
  another net; AssignSplitPlanes gives the enclosed split plane that net. }
Var
  Count, I, J : Integer;
  X1, Y1, X2, Y2, MinX, MinY, MaxX, MaxY : TCoord;
Begin
  Count := NI(3);
  MinX := 2147483647; MinY := 2147483647; MaxX := -2147483647; MaxY := -2147483647;
  For I := 0 To Count - 1 Do
  Begin
    J := (I + 1) Mod Count;
    X1 := Ox + CC(4 + 2 * I); Y1 := Oy + CC(5 + 2 * I);
    X2 := Ox + CC(4 + 2 * J); Y2 := Oy + CC(5 + 2 * J);
    If X1 < MinX Then MinX := X1;
    If X1 > MaxX Then MaxX := X1;
    If Y1 < MinY Then MinY := Y1;
    If Y1 > MaxY Then MaxY := Y1;
    AddTrack(Nil, Board, F(1), X1, Y1, X2, Y2, MMsToCoord(0.5), '');
  End;
  SplitNets.Add(F(2));
  SplitBoxes.Add(IntToStr(MinX) + ',' + IntToStr(MinY) + ',' + IntToStr(MaxX) + ',' + IntToStr(MaxY));
  L('split line for ' + F(2) + ' on ' + F(1));
End;

Procedure AssignSplitPlanes(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  SplitObject : IPCB_SplitPlane;
  Box : TStringList;
  Rect : TCoordRect;
  I : Integer;
Begin
  Try Board.RebuildSplitBoardRegions(True); Except L('RebuildSplitBoardRegions: ' + ExceptionMessage); End;
  Box := TStringList.Create;
  Box.Delimiter := ',';
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eSplitPlaneObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  SplitObject := Iterator.FirstPCBObject;
  While SplitObject <> Nil Do
  Begin
    Rect := SplitObject.BoundingRectangle;
    For I := 0 To SplitNets.Count - 1 Do
    Begin
      Box.DelimitedText := SplitBoxes[I];
      If (Rect.Left >= StrToInt(Box[0]) - MMsToCoord(1)) And (Rect.Right <= StrToInt(Box[2]) + MMsToCoord(1))
        And (Rect.Bottom >= StrToInt(Box[1]) - MMsToCoord(1)) And (Rect.Top <= StrToInt(Box[3]) + MMsToCoord(1)) Then
      Begin
        SplitObject.Net := FindNet(Board, SplitNets[I]);
        L('split plane on ' + Layer2String(SplitObject.Layer) + ' assigned ' + SplitNets[I]);
      End;
    End;
    SplitObject := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
End;

Procedure AddKeepOutRegion(Board : IPCB_Board; Layer : TLayer; Tracks, Vias, Pour : Boolean);
Var
  Region : IPCB_Region;
Begin
  Region := MakeRegion(7, Ox, Oy);
  Region.Layer := Layer;
  Region.IsKeepout := True;
  If Tracks And Vias And Pour Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via, eKeepout_Track, eKeepout_Copper))
  Else If Tracks And Vias Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via, eKeepout_Track))
  Else If Tracks And Pour Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Track, eKeepout_Copper))
  Else If Vias And Pour Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via, eKeepout_Copper))
  Else If Tracks Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Track))
  Else If Vias Then Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via))
  Else Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Copper));
  Board.AddPCBObject(Region);
End;

Procedure AddPlaneVoid(Board : IPCB_Board; Layer : TLayer);
{ A region on a plane layer is a void in the plane's copper. }
Var
  Region : IPCB_Region;
Begin
  Region := MakeRegion(7, Ox, Oy);
  Region.Layer := Layer;
  Board.AddPCBObject(Region);
End;

Procedure AddKeepOut(Board : IPCB_Board);
{ KEEPOUT record: name, layer (ALL for every copper layer), no tracks, no vias, no pour, no parts, count, points.
  Altium plane layers take no keep-out regions; a rule area that keeps pour off a plane becomes a void there. }
Var
  Tracks, Vias, Pour : Boolean;
  I : Integer;
Begin
  Tracks := F(3) = '1';
  Vias := F(4) = '1';
  Pour := F(5) = '1';
  If F(2) = 'ALL' Then
  Begin
    If Tracks Or Vias Or Pour Then AddKeepOutRegion(Board, eKeepOutLayer, Tracks, Vias, Pour);
    If Pour Then
      For I := 0 To PlaneLayers.Count - 1 Do AddPlaneVoid(Board, LayerOf(PlaneLayers.Names[I]));
  End
  Else If IsPlaneName(F(2)) Then
  Begin
    If Pour Then AddPlaneVoid(Board, LayerOf(F(2)));
  End
  Else If Tracks Or Vias Or Pour Then
    AddKeepOutRegion(Board, LayerOf(F(2)), Tracks, Vias, Pour);
End;

Procedure ApplyStackup(Board : IPCB_Board; Kind : String);
{ Copper thickness, dielectric type, material, height and permittivity of the layer stack; F(1) names
  the copper layer, or the side for the solder mask. Each value is read back into the log. }
Var
  Layer, Dielectric : Variant;
Begin
  If Kind = 'STACKMASK' Then
  Begin
    If F(1) = 'TOP' Then Dielectric := Board.LayerStack.DielectricTop
    Else Dielectric := Board.LayerStack.DielectricBottom;
    Dielectric.DielectricType := eSurfaceMaterial;
    Dielectric.DielectricMaterial := 'Solder Resist';
    Dielectric.DielectricHeight := CC(2);
    Dielectric.DielectricConstant := NI(3) / 1000.0;
    L('stack mask ' + F(1) + ' ' + FloatToStr(CoordToMMs(Dielectric.DielectricHeight)) + ' mm, er '
      + FloatToStr(Dielectric.DielectricConstant));
    Exit;
  End;
  Layer := Board.LayerStack_V7.LayerObject_V7[LayerOf(F(1))];
  If Kind = 'STACKCOPPER' Then
  Begin
    Layer.CopperThickness := CC(2);
    L('stack copper ' + F(1) + ' ' + FloatToStr(CoordToMMs(Layer.CopperThickness)) + ' mm');
    Exit;
  End;
  Dielectric := Layer.Dielectric;
  If F(2) = 'CORE' Then Dielectric.DielectricType := eCore Else Dielectric.DielectricType := ePrePreg;
  Dielectric.DielectricMaterial := F(3);
  Dielectric.DielectricHeight := CC(4);
  Dielectric.DielectricConstant := NI(5) / 1000.0;
  L('stack dielectric below ' + F(1) + ' ' + F(2) + ' ' + Dielectric.DielectricMaterial + ' '
    + FloatToStr(CoordToMMs(Dielectric.DielectricHeight)) + ' mm, er ' + FloatToStr(Dielectric.DielectricConstant));
End;

Procedure BuildPcbLibrary(OutputFolder : String);
Var
  Doc : IServerDocument;
  Lib : IPCB_Library;
  LibComp : IPCB_LibComponent;
  Line, Kind, Current : String;
  I : Integer;
  LOx, LOy : TCoord;
  Obj : IPCB_Primitive;
Begin
  Doc := CreateNewDocumentFromDocumentKind('PCBLIB');
  Lib := PCBServer.GetCurrentPCBLibrary;
  If Lib = Nil Then
  Begin
    L('no pcb library');
    Exit;
  End;
  LOx := Lib.Board.XOrigin;
  LOy := Lib.Board.YOrigin;
  LibComp := Nil;
  Current := '';
  PCBServer.PreProcess;
  For I := 0 To Data.Count - 1 Do
  Begin
    Line := Data[I];
    If Copy(Line, 1, 1) <> 'L' Then Continue;
    Split(Line);
    Kind := F(0);
    Try
      If Kind = 'LIBFP' Then
      Begin
        L('footprint ' + F(1));
        LibComp := PCBServer.CreatePCBLibComp;
        LibComp.Name := F(1);
        LibComp.Description := F(2);
        Lib.RegisterComponent(LibComp);
        Lib.CurrentComponent := LibComp;
        Current := F(1);
      End
      Else If (LibComp <> Nil) And (F(1) = Current) Then
      Begin
        If Kind = 'LPAD' Then
        Begin
          Obj := MakePad(2, LOx, LOy);
          LibComp.AddPCBObject(Obj);
          ApplyPadMasks(Obj, 2);
          RegisterPrimitive(Lib.Board, Obj);
        End
        Else If Kind = 'LTRACK' Then AddTrack(LibComp, Lib.Board, F(2), LOx + CC(3), LOy + CC(4), LOx + CC(5), LOy + CC(6), CC(7), '')
        Else If Kind = 'LARC' Then AddArc(LibComp, Lib.Board, F(2), LOx + CC(3), LOy + CC(4), CC(5), AA(6), AA(7), CC(8), '')
        Else If Kind = 'LFILLCIRCLE' Then AddArc(LibComp, Lib.Board, F(2), LOx + CC(3), LOy + CC(4), CC(5) Div 2, 0, 360, CC(5), '')
        Else If Kind = 'LREGION' Then
        Begin
          Obj := MakeRegion(3, LOx, LOy);
          Obj.Layer := LayerOf(F(2));
          LibComp.AddPCBObject(Obj);
          RegisterPrimitive(Lib.Board, Obj);
        End
        Else If Kind = 'LBODY' Then
          AddBody(LibComp, F(2), AA(3), AA(4), AA(5), CC(6), -CC(7), CC(8), False, LOx, LOy);
      End;
    Except
      L('library line ' + IntToStr(I) + ' ' + Kind + ': ' + ExceptionMessage);
    End;
  End;
  PCBServer.PostProcess;
  Try
    Lib.RemoveComponent(Lib.GetComponentByName('PCBCOMPONENT_1'));
  Except
  End;
  Lib.Board.ViewManager_FullUpdate;
  DoSave(Doc, OutputFolder + 'DigitalStethoscope.PcbLib', 'PCBLIB');
End;

Procedure ReportPads(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  Pad : IPCB_Pad;
  Total, Drilled, Shown : Integer;
Begin
  Total := 0; Drilled := 0; Shown := 0;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(ePadObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Pad := Iterator.FirstPCBObject;
  While Pad <> Nil Do
  Begin
    Total := Total + 1;
    If Pad.HoleSize > 0 Then Drilled := Drilled + 1;
    If (Pad.Layer = eMultiLayer) And (Shown < 5) Then
    Begin
      L('multilayer pad ' + Pad.Name + ' hole ' + IntToStr(Pad.HoleSize) + ' plated ' + BoolToStr(Pad.Plated, True));
      Shown := Shown + 1;
    End;
    Pad := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
  L('pads ' + IntToStr(Total) + ', drilled ' + IntToStr(Drilled));
End;

Procedure FinishComponent(Board : IPCB_Board);
{ Adds the component after its pads, graphics and bodies, so the board registers them with it, then
  places the designator where the KiCad silkscreen has it: fields 12 board-only, 13 visible, 18 net tie,
  14/15 anchor, 16 rotation, 17 height. }
Begin
  If PendingComp = Nil Then Exit;
  Board.AddPCBObject(PendingComp);
  RegisterPrimitive(Board, PendingComp);
  Split(PendingLine);
  Try
    If F(13) <> '' Then
    Begin
      PendingComp.NameOn := (F(12) <> '1') And (F(13) = '1');
      PendingComp.NameAutoPosition := eAutoPos_Manual;
      PendingComp.Name.Size := CC(17);
      PendingComp.Name.Width := Round(CC(17) * 0.1875);
      PendingComp.Name.Rotation := AA(16);
      PendingComp.Name.MirrorFlag := F(6) = 'B';
      PendingComp.Name.XLocation := Ox + CC(14);
      PendingComp.Name.YLocation := Oy + CC(15);
      PendingComp.Name.GraphicallyInvalidate;
    End;
  Except
    L('designator place ' + F(1) + ': ' + ExceptionMessage);
  End;
  PendingComp := Nil;
End;

Procedure AddNetClasses(Board : IPCB_Board);
{ NETCLASS records: class name, nets separated by commas. }
Var
  I, J : Integer;
  NetClass : IPCB_ObjectClass;
  Members : TStringList;
Begin
  Members := TStringList.Create;
  Members.Delimiter := ',';
  Members.StrictDelimiter := True;
  For I := 0 To Data.Count - 1 Do
  Begin
    If Copy(Data[I], 1, 9) <> 'NETCLASS|' Then Continue;
    Split(Data[I]);
    Try
      NetClass := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
      NetClass.SuperClass := False;
      NetClass.Name := F(1);
      Members.DelimitedText := F(2);
      For J := 0 To Members.Count - 1 Do NetClass.AddMemberByName(Members[J]);
      Board.AddPCBObject(NetClass);
      L('net class ' + F(1) + ' nets ' + IntToStr(Members.Count));
    Except
      L('net class ' + F(1) + ': ' + ExceptionMessage);
    End;
  End;
End;

Procedure SetRoutingView(Board : IPCB_Board);
{ The saved view shows what hand routing needs: the six copper layers, Multi-Layer for through-hole pads and
  vias, the Keep-Out layer and the system layers (connection lines, DRC markers, pad and via holes). Overlay,
  paste, solder mask, drill guide and drawing and every mechanical layer, which carry the 3D bodies and the
  assembly outlines, are hidden. TLayer runs from eTopLayer (1) to eViaHoleLayer (82), then Mechanical 17 to 32. }
Var
  Layer : Integer;
Begin
  For Layer := 1 To 98 Do
    Try Board.LayerIsDisplayed[Layer] := False; Except End;
  Board.LayerIsDisplayed[eTopLayer] := True;
  Board.LayerIsDisplayed[eMidLayer1] := True;
  Board.LayerIsDisplayed[eBottomLayer] := True;
  Board.LayerIsDisplayed[eInternalPlane1] := True;
  Board.LayerIsDisplayed[eInternalPlane2] := True;
  Board.LayerIsDisplayed[eInternalPlane3] := True;
  Board.LayerIsDisplayed[eMultiLayer] := True;
  Board.LayerIsDisplayed[eKeepOutLayer] := True;
  For Layer := eConnectLayer To eViaHoleLayer Do
    Try Board.LayerIsDisplayed[Layer] := True; Except End;
  Board.CurrentLayer := eTopLayer;
  L('routing view set');
End;

Procedure BuildPcb(OutputFolder : String);
Var
  Doc : IServerDocument;
  Board : IPCB_Board;
  Line, Kind : String;
  I, Index : Integer;
  Comp : IPCB_Component;
  Obj : IPCB_Primitive;
  Via : IPCB_Via;
  Text : IPCB_Text;
  Track : IPCB_Track;
  Arc : IPCB_Arc;
  PolygonsOk : Boolean;
Begin
  Doc := CreateNewDocumentFromDocumentKind('PCB');
  Board := PCBServer.GetCurrentPCBBoard;
  If Board = Nil Then
  Begin
    L('no board');
    Exit;
  End;
  Ox := Board.XOrigin;
  Oy := Board.YOrigin;
  L('pcb document ' + Board.FileName);
  ConfigureLayers(Board);
  ConfigureRules(Board);
  PCBServer.PreProcess;
  PendingComp := Nil;
  PolygonsOk := True;
  For I := 0 To Data.Count - 1 Do
  Begin
    Line := Data[I];
    Split(Line);
    Kind := F(0);
    If (Kind <> 'PAD') And (Kind <> 'CTRACK') And (Kind <> 'CARC') And (Kind <> 'CREGION') And (Kind <> 'CBODY') And (Kind <> 'CFILLCIRCLE') Then
    Begin
      FinishComponent(Board);
      Split(Line);
    End;
    Try
      If Kind = 'NET' Then FindNet(Board, F(1))
      Else If Pos('STACK', Kind) = 1 Then ApplyStackup(Board, Kind)
      Else If Kind = 'BOUTLINE' Then
      Begin
        If Not SetBoardOutline(Board, 1) Then L('board outline not set');
      End
      Else If Kind = 'GTRACK' Then AddTrack(Nil, Board, F(2), Ox + CC(3), Oy + CC(4), Ox + CC(5), Oy + CC(6), CC(7), '')
      Else If Kind = 'GARC' Then AddArc(Nil, Board, F(2), Ox + CC(3), Oy + CC(4), CC(5), AA(6), AA(7), CC(8), '')
      Else If Kind = 'OUTLINE_TRACK' Then AddTrack(Nil, Board, 'OUTLINE', Ox + CC(3), Oy + CC(4), Ox + CC(5), Oy + CC(6), CC(7), '')
      Else If Kind = 'OUTLINE_ARC' Then AddArc(Nil, Board, 'OUTLINE', Ox + CC(3), Oy + CC(4), CC(5), AA(6), AA(7), CC(8), '')
      Else If Kind = 'COMP' Then
      Begin
        Comp := PCBServer.PCBObjectFactory(eComponentObject, eNoDimension, eCreate_Default);
        Comp.X := Ox + CC(3);
        Comp.Y := Oy + CC(4);
        Comp.Rotation := AA(5);
        If F(6) = 'B' Then Comp.Layer := eBottomLayer Else Comp.Layer := eTopLayer;
        Comp.Pattern := F(2);
        Comp.SourceFootprintLibrary := 'DigitalStethoscope.PcbLib';
        Comp.Name.Text := F(1);
        Comp.Comment.Text := F(7);
        Comp.NameOn := True;
        Try
          Comp.Name.Size := MMsToCoord(0.8);
          Comp.Name.Width := MMsToCoord(0.12);
          Comp.Name.Layer := eTopOverlay;
          If F(6) = 'B' Then Comp.Name.Layer := eBottomOverlay;
          If F(12) = '1' Then Comp.NameOn := False;
        Except
          L('designator style: ' + ExceptionMessage);
        End;
        Comp.CommentOn := False;
        { A net tie (solder jumper) joins the nets of its pads with its own copper. }
        If F(18) = '1' Then Comp.ComponentKind := eComponentKind_NetTie_BOM;
        Comp.SourceDesignator := F(1);
        Comp.SourceUniqueId := '\' + Copy(F(1) + 'XXXXXXXX', 1, 8);
        PendingComp := Comp;
        PendingLine := Line;
        CompNames.Add(F(1));
        CompObjects.Add(Comp);
      End
      Else If (Kind = 'PAD') Or (Kind = 'CTRACK') Or (Kind = 'CARC') Or (Kind = 'CREGION') Or (Kind = 'CBODY') Or (Kind = 'CFILLCIRCLE') Then
      Begin
        Index := CompNames.IndexOf(F(1));
        If Index < 0 Then Continue;
        Comp := CompObjects[Index];
        If Kind = 'PAD' Then
        Begin
          Obj := MakePad(2, Ox, Oy);
          If F(20) <> '' Then Obj.Net := FindNet(Board, F(20));
          Comp.AddPCBObject(Obj);
          ApplyPadMasks(Obj, 2);
        End
        Else If Kind = 'CTRACK' Then AddTrack(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), Ox + CC(5), Oy + CC(6), CC(7), '')
        Else If Kind = 'CARC' Then AddArc(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), CC(5), AA(6), AA(7), CC(8), F(9))
        Else If Kind = 'CFILLCIRCLE' Then AddArc(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), CC(5) Div 2, 0, 360, CC(5), '')
        Else If Kind = 'CREGION' Then
        Begin
          Obj := MakeRegion(3, Ox, Oy);
          Obj.Layer := LayerOf(F(2));
          { A custom pad's copper carries the pad's net after its points. }
          If F(4 + 2 * NI(3)) <> '' Then Obj.Net := FindNet(Board, F(4 + 2 * NI(3)));
          Comp.AddPCBObject(Obj);
          RegisterPrimitive(Board, Obj);
        End
        Else If Kind = 'CBODY' Then
          AddBody(Comp, F(2), AA(3), AA(4), AA(5), CC(6), -CC(7), CC(8), F(9) = '1', Comp.X, Comp.Y);
      End
      Else If Kind = 'TRACK' Then
      Begin
        Track := AddTrack(Nil, Board, F(1), Ox + CC(2), Oy + CC(3), Ox + CC(4), Oy + CC(5), CC(6), F(7));
        Track.Moveable := F(8) <> '1';
      End
      Else If Kind = 'ARC' Then
      Begin
        Arc := AddArc(Nil, Board, F(1), Ox + CC(2), Oy + CC(3), CC(4), AA(5), AA(6), CC(7), F(8));
        Arc.Moveable := F(9) <> '1';
      End
      Else If Kind = 'VIA' Then
      Begin
        Via := PCBServer.PCBObjectFactory(eViaObject, eNoDimension, eCreate_Default);
        Via.X := Ox + CC(1); Via.Y := Oy + CC(2);
        Via.Size := CC(3); Via.HoleSize := CC(4);
        Via.LowLayer := eBottomLayer; Via.HighLayer := eTopLayer;
        If F(5) <> '' Then Via.Net := FindNet(Board, F(5));
        { Tenting set on the via itself in manual mask mode is saved with the document; a tenting
          rule is not. }
        Try
          Via.SolderMaskExpansionMode := eMaskExpansionMode_Manual;
          Via.IsTenting_Top := True;
          Via.IsTenting_Bottom := True;
        Except
          L('via tenting: ' + ExceptionMessage);
        End;
        Via.Moveable := F(6) <> '1';
        Board.AddPCBObject(Via);
      End
      Else If Kind = 'TEXT' Then
      Begin
        Text := PCBServer.PCBObjectFactory(eTextObject, eNoDimension, eCreate_Default);
        Text.XLocation := Ox + CC(2); Text.YLocation := Oy + CC(3);
        Text.Size := CC(4);
        Text.Width := Round(CC(4) * 0.1875);
        Text.Rotation := AA(5);
        Text.Layer := LayerOf(F(1));
        Text.MirrorFlag := F(6) = '1';
        Text.Text := F(7);
        Board.AddPCBObject(Text);
      End
      Else If Kind = 'KEEPOUT' Then AddKeepOut(Board)
      Else If Kind = 'SPLIT' Then AddSplitLines(Board)
      Else If Kind = 'POLY' Then
      Begin
        If Not MakePolygon(Board, 1) Then PolygonsOk := False;
      End
      Else If Kind = 'NREGION' Then
      Begin
        { A solid copper region of a net, such as a teardrop: layer, net, point count, points. }
        Obj := MakeRegion(3, Ox, Oy);
        Obj.Layer := LayerOf(F(1));
        Obj.Net := FindNet(Board, F(2));
        Board.AddPCBObject(Obj);
      End;
    Except
      L('board line ' + IntToStr(I) + ' ' + Kind + ': ' + ExceptionMessage);
    End;
  End;
  FinishComponent(Board);
  PCBServer.PostProcess;
  AssignSplitPlanes(Board);
  AddNetClasses(Board);
  AddExchangeRules(Board);
  AddMicrophoneRules(Board);
  RepourPolygons(Board);
  Try Board.DisplayUnit := eMetric; Except L('display unit: ' + ExceptionMessage); End;
  L('components ' + IntToStr(CompNames.Count) + ', nets ' + IntToStr(NetNames.Count));
  ReportPads(Board);
  SetRoutingView(Board);
  Board.ViewManager_FullUpdate;
  DoSave(Doc, OutputFolder + 'DigitalStethoscope.PcbDoc', 'PCB');
End;

Function SchPoint(XI, YI : Integer) : TLocation;
Begin
  Result := Point(MilsToCoord(NI(XI)), MilsToCoord(NI(YI)));
End;

Procedure AddSchGraphic(Owner : ISch_Component; Kind : String; DX, DY : Integer);
Var
  Rect : ISch_Rectangle;
  Poly : ISch_Polyline;
  Arc : ISch_Arc;
  Count, I : Integer;
Begin
  If Kind = 'SRECT' Then
  Begin
    Rect := SchServer.SchObjectFactory(eRectangle, eCreate_Default);
    Rect.Location := Point(MilsToCoord(NI(2) - DX), MilsToCoord(NI(3) - DY));
    Rect.Corner := Point(MilsToCoord(NI(4) - DX), MilsToCoord(NI(5) - DY));
    Rect.LineWidth := eSmall;
    Rect.IsSolid := True;
    Rect.OwnerPartId := Owner.CurrentPartID;
    Rect.OwnerPartDisplayMode := Owner.DisplayMode;
    Owner.AddSchObject(Rect);
  End
  Else If Kind = 'SLINE' Then
  Begin
    Poly := SchServer.SchObjectFactory(ePolyline, eCreate_Default);
    Count := NI(2);
    Poly.VerticesCount := Count;
    For I := 1 To Count Do
      Poly.Vertex[I] := Point(MilsToCoord(NI(1 + 2 * I) - DX), MilsToCoord(NI(2 + 2 * I) - DY));
    Poly.LineWidth := eSmall;
    Poly.OwnerPartId := Owner.CurrentPartID;
    Poly.OwnerPartDisplayMode := Owner.DisplayMode;
    Owner.AddSchObject(Poly);
  End
  Else If (Kind = 'SCIRCLE') Or (Kind = 'SARC') Then
  Begin
    Arc := SchServer.SchObjectFactory(eArc, eCreate_Default);
    Arc.Location := Point(MilsToCoord(NI(2) - DX), MilsToCoord(NI(3) - DY));
    Arc.Radius := MilsToCoord(NI(4));
    If Kind = 'SCIRCLE' Then
    Begin
      Arc.StartAngle := 0; Arc.EndAngle := 360;
    End
    Else
    Begin
      Arc.StartAngle := AA(5); Arc.EndAngle := AA(6);
    End;
    Arc.LineWidth := eSmall;
    Arc.OwnerPartId := Owner.CurrentPartID;
    Arc.OwnerPartDisplayMode := Owner.DisplayMode;
    Owner.AddSchObject(Arc);
  End;
End;

Function MakeSchPin(Owner : ISch_Component; DX, DY : Integer) : ISch_Pin;
Var
  Pin : ISch_Pin;
  Angle : Integer;
Begin
  { Fields: SPIN|ref|number|name|hot x|hot y|body x|body y|outward angle|length|hidden }
  Pin := SchServer.SchObjectFactory(ePin, eCreate_Default);
  Pin.Designator := F(2);
  Pin.Name := F(3);
  Pin.Location := Point(MilsToCoord(NI(6) - DX), MilsToCoord(NI(7) - DY));
  Angle := NI(8);
  If Angle = 0 Then Pin.Orientation := eRotate0
  Else If Angle = 90 Then Pin.Orientation := eRotate90
  Else If Angle = 180 Then Pin.Orientation := eRotate180
  Else Pin.Orientation := eRotate270;
  Pin.PinLength := MilsToCoord(NI(9));
  Pin.Electrical := eElectricPassive;
  Pin.IsHidden := False;
  Pin.ShowName := (F(3) <> '~') And (F(3) <> '') And (F(3) <> F(2));
  Pin.OwnerPartId := Owner.CurrentPartID;
  Pin.OwnerPartDisplayMode := Owner.DisplayMode;
  Owner.AddSchObject(Pin);
  Result := Pin;
End;

Procedure AddParameter(Owner : ISch_Component; Name, Value : String);
Var
  Parameter : ISch_Parameter;
Begin
  Parameter := SchServer.SchObjectFactory(eParameter, eCreate_Default);
  Parameter.Name := Name;
  Parameter.Text := Value;
  Parameter.IsHidden := True;
  Parameter.Location := Owner.Location;
  Owner.AddSchObject(Parameter);
End;

Procedure BuildSchematics(OutputFolder : String);
Var
  Doc, LibDoc : IServerDocument;
  Sheet : ISch_Document;
  SchLib : ISch_Lib;
  Comp, LibComp : ISch_Component;
  Line, Kind, CurrentSheet, CurrentComp : String;
  I, CompX, CompY, Width, Height : Integer;
  Wire : ISch_Wire;
  Power : ISch_PowerObject;
  NoErc : ISch_NoERC;
  Lab : ISch_Label;
  Impl : ISch_Implementation;
  LibNames : TStringList;
  Building : Boolean;
  Revision : ISch_Parameter;
Begin
  LibNames := TStringList.Create;
  LibDoc := CreateNewDocumentFromDocumentKind('SCHLIB');
  SchLib := SchServer.GetCurrentSchDocument;
  Doc := Nil;
  Sheet := Nil;
  Comp := Nil;
  LibComp := Nil;
  CurrentSheet := '';
  CurrentComp := '';
  For I := 0 To Data.Count - 1 Do
  Begin
    Line := Data[I];
    If Copy(Line, 1, 1) <> 'S' Then Continue;
    Split(Line);
    Kind := F(0);
    Try
      If Kind = 'SHEET' Then
      Begin
        If Sheet <> Nil Then
        Begin
          SchServer.ProcessControl.PostProcess(Sheet, '');
          Doc := Client.GetDocumentByPath(Sheet.DocumentName);
          DoSave(Doc, OutputFolder + CurrentSheet + '.SchDoc', 'SCH');
        End;
        Doc := CreateNewDocumentFromDocumentKind('SCH');
        Sheet := SchServer.GetCurrentSchDocument;
        SchServer.ProcessControl.PreProcess(Sheet, '');
        CurrentSheet := F(1);
        Width := NI(2);
        If Width > 20000 Then Sheet.SheetStyle := eSheetA2 Else Sheet.SheetStyle := eSheetA3;
        Try Sheet.Title := F(4); Except End;
        Try
          Revision := SchServer.SchObjectFactory(eParameter, eCreate_Default);
          Revision.Name := 'Revision';
          Revision.Text := F(5);
          Revision.IsHidden := True;
          Sheet.AddSchObject(Revision);
        Except End;
        Comp := Nil;
      End
      Else If Kind = 'SCOMP' Then
      Begin
        Comp := SchServer.SchObjectFactory(eSchComponent, eCreate_Default);
        CompX := NI(4);
        CompY := NI(5);
        Comp.CurrentPartID := 1;
        Comp.DisplayMode := 0;
        Comp.LibReference := F(3);
        Comp.Designator.Text := F(2);
        Comp.Comment.Text := F(6);
        Comp.ComponentDescription := F(13);
        Comp.SourceLibraryName := 'DigitalStethoscope.SchLib';
        Comp.UniqueId := Copy(F(2) + 'XXXXXXXX', 1, 8);
        Comp.Location := Point(MilsToCoord(CompX), MilsToCoord(CompY));
        Comp.Designator.Location := Point(MilsToCoord(CompX + 60), MilsToCoord(CompY + 60));
        Comp.Comment.Location := Point(MilsToCoord(CompX + 60), MilsToCoord(CompY - 60));
        AddParameter(Comp, 'LCSC Part #', F(8));
        AddParameter(Comp, 'Manufacturer Part Number', F(9));
        AddParameter(Comp, 'Manufacturer', F(10));
        AddParameter(Comp, 'Assembly', F(11));
        Try
          Impl := Comp.AddSchImplementation;
          Impl.ModelName := F(7);
          Impl.ModelType := 'PCBLIB';
          Impl.IsCurrent := True;
          Impl.AddDataFileLink(F(7), 'DigitalStethoscope.PcbLib', 'PCBLIB');
        Except
          L('implementation ' + F(2) + ': ' + ExceptionMessage);
        End;
        Sheet.AddSchObject(Comp);
        CurrentComp := F(2);
        Building := LibNames.IndexOf(F(3)) < 0;
        If Building Then
        Begin
          LibNames.Add(F(3));
          LibComp := SchServer.SchObjectFactory(eSchComponent, eCreate_Default);
          LibComp.CurrentPartID := 1;
          LibComp.DisplayMode := 0;
          LibComp.LibReference := F(3);
          LibComp.Designator.Text := F(2);
          LibComp.Comment.Text := F(6);
          LibComp.ComponentDescription := F(13);
          LibComp.Location := Point(0, 0);
          SchLib.AddSchComponent(LibComp);
        End
        Else
          LibComp := Nil;
      End
      Else If (Kind = 'SRECT') Or (Kind = 'SLINE') Or (Kind = 'SCIRCLE') Or (Kind = 'SARC') Then
      Begin
        If (Comp <> Nil) And (F(1) = CurrentComp) Then
        Begin
          AddSchGraphic(Comp, Kind, 0, 0);
          If LibComp <> Nil Then AddSchGraphic(LibComp, Kind, CompX, CompY);
        End;
      End
      Else If Kind = 'SPIN' Then
      Begin
        If (Comp <> Nil) And (F(1) = CurrentComp) Then
        Begin
          MakeSchPin(Comp, 0, 0);
          If LibComp <> Nil Then MakeSchPin(LibComp, CompX, CompY);
        End;
      End
      Else If Kind = 'SWIRE' Then
      Begin
        Wire := SchServer.SchObjectFactory(eWire, eCreate_Default);
        Wire.Location := SchPoint(2, 3);
        Wire.InsertVertex := 1;
        Wire.SetState_Vertex(1, SchPoint(2, 3));
        Wire.InsertVertex := 2;
        Wire.SetState_Vertex(2, SchPoint(4, 5));
        Sheet.AddSchObject(Wire);
      End
      Else If Kind = 'SPORT' Then
      Begin
        Power := SchServer.SchObjectFactory(ePowerObject, eCreate_Default);
        Power.Location := SchPoint(3, 4);
        Power.Text := F(2);
        Power.ShowNetName := True;
        If (F(2) = 'GND') Then Power.Style := ePowerGndPower Else Power.Style := ePowerBar;
        If NI(5) = 0 Then Power.Orientation := eRotate0
        Else If NI(5) = 90 Then Power.Orientation := eRotate90
        Else If NI(5) = 180 Then Power.Orientation := eRotate180
        Else Power.Orientation := eRotate270;
        Sheet.AddSchObject(Power);
      End
      Else If Kind = 'SNC' Then
      Begin
        NoErc := SchServer.SchObjectFactory(eNoERC, eCreate_Default);
        NoErc.Location := SchPoint(2, 3);
        Sheet.AddSchObject(NoErc);
      End
      Else If Kind = 'STEXT' Then
      Begin
        Lab := SchServer.SchObjectFactory(eLabel, eCreate_Default);
        Lab.Location := SchPoint(2, 3);
        Lab.Text := F(4);
        Sheet.AddSchObject(Lab);
      End;
    Except
      L('schematic line ' + IntToStr(I) + ' ' + Kind + ': ' + ExceptionMessage);
    End;
  End;
  If Sheet <> Nil Then
  Begin
    SchServer.ProcessControl.PostProcess(Sheet, '');
    Doc := Client.GetDocumentByPath(Sheet.DocumentName);
    DoSave(Doc, OutputFolder + CurrentSheet + '.SchDoc', 'SCH');
  End;
  Try
    SchLib.RemoveSchComponent(SchLib.GetState_SchComponentByLibRef('Component_1'));
  Except
  End;
  L('sheet document name example: ' + SchLib.DocumentName);
  DoSave(LibDoc, OutputFolder + 'DigitalStethoscope.SchLib', 'SCHLIB');
End;

Procedure CompileAndReport(ProjectPath, NetlistPath : String);
Var
  Workspace : IWorkspace;
  Project : IProject;
  Flat : IDocument;
  Net : INet;
  Pin : IPin;
  OutList : TStringList;
  I, J : Integer;
Begin
  ResetParameters;
  AddStringParameter('ObjectKind', 'Project');
  AddStringParameter('FileName', ProjectPath);
  RunProcess('WorkspaceManager:OpenObject');
  Workspace := GetWorkspace;
  Project := Workspace.DM_GetProjectFromPath(ProjectPath);
  If Project = Nil Then Project := Workspace.DM_FocusedProject;
  If Project = Nil Then
  Begin
    L('project not open');
    Exit;
  End;
  Project.DM_Compile;
  Flat := Project.DM_DocumentFlattened;
  OutList := TStringList.Create;
  If Flat <> Nil Then
    For I := 0 To Flat.DM_NetCount - 1 Do
    Begin
      Net := Flat.DM_Nets(I);
      For J := 0 To Net.DM_PinCount - 1 Do
      Begin
        Pin := Net.DM_Pins(J);
        OutList.Add(Net.DM_NetName + '|' + Pin.DM_LogicalPartDesignator + '|' + Pin.DM_PinNumber);
      End;
    End;
  OutList.SaveToFile(NetlistPath);
  L('netlist lines ' + IntToStr(OutList.Count));
End;

Procedure RunOutputs(OutJobPath, Medium : String);
Var
  Doc : IServerDocument;
Begin
  Doc := Client.OpenDocument('OUTPUTJOB', OutJobPath);
  If Doc = Nil Then
  Begin
    L('outjob not opened');
    Exit;
  End;
  Client.ShowDocument(Doc);
  ResetParameters;
  AddStringParameter('Action', 'Run');
  AddStringParameter('OutputMedium', Medium);
  AddStringParameter('ObjectKind', 'OutputBatch');
  RunProcess('WorkSpaceManager:GenerateReport');
  L('output medium ' + Medium + ' run');
End;

Procedure V(S : String);
Begin
  Report.Add(S);
  Report.SaveToFile(Settings.Values['Verification']);
End;

Function FirstClassNet(ClassName : String) : String;
{ The first net of a NETCLASS record. }
Var
  I : Integer;
  Members : TStringList;
Begin
  Result := '';
  Members := TStringList.Create;
  Members.Delimiter := ',';
  Members.StrictDelimiter := True;
  For I := 0 To Data.Count - 1 Do
  Begin
    If Copy(Data[I], 1, 9) <> 'NETCLASS|' Then Continue;
    Split(Data[I]);
    If F(1) = ClassName Then
    Begin
      Members.DelimitedText := F(2);
      Result := Members[0];
    End;
  End;
End;

Function ExistingNet(Board : IPCB_Board; Name : String) : IPCB_Net;
Var
  Iterator : IPCB_BoardIterator;
  Net : IPCB_Net;
Begin
  Result := Nil;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eNetObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Net := Iterator.FirstPCBObject;
  While Net <> Nil Do
  Begin
    If Net.Name = Name Then Result := Net;
    Net := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
End;

Function ProbeTrack(Board : IPCB_Board; X1, Y1, X2, Y2, Width : TCoord; Net : IPCB_Net) : IPCB_Track;
Begin
  Result := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
  Result.X1 := X1; Result.Y1 := Y1; Result.X2 := X2; Result.Y2 := Y2;
  Result.Width := Width;
  Result.Layer := eTopLayer;
  If Net <> Nil Then Result.Net := Net;
  Board.AddPCBObject(Result);
  Probes.Add(Result);
End;

Function ProbeVia(Board : IPCB_Board; X, Y, Size, Hole : TCoord; Net : IPCB_Net) : IPCB_Via;
Begin
  Result := PCBServer.PCBObjectFactory(eViaObject, eNoDimension, eCreate_Default);
  Result.X := X; Result.Y := Y; Result.Size := Size; Result.HoleSize := Hole;
  Result.LowLayer := eBottomLayer; Result.HighLayer := eTopLayer;
  If Net <> Nil Then Result.Net := Net;
  Board.AddPCBObject(Result);
  Probes.Add(Result);
End;

Procedure Expect(Board : IPCB_Board; Title : String; P1, P2 : IPCB_Primitive; Kind : Integer; Wanted : Boolean);
{ Finds the rule that governs the probe and checks it: TEST|title|rule|expected|found|PASS or FAIL. }
Var
  Rule : IPCB_Rule;
  Found : Boolean;
  Verdict, Distance : String;
Begin
  Try
    If P2 = Nil Then Rule := Board.FindDominantRuleForObject(P1, Kind)
    Else Rule := Board.FindDominantRuleForObjectPair(P1, P2, Kind);
    If Rule = Nil Then
    Begin
      V('TEST|' + Title + '|no rule||FAIL');
      Exit;
    End;
    Found := Rule.ActualCheck(P1, P2) <> Nil;
    If Found = Wanted Then Verdict := 'PASS' Else Verdict := 'FAIL';
    Distance := '';
    If P2 <> Nil Then Distance := ' at ' + FormatFloat('0.000', CoordToMMs(Board.PrimPrimDistance(P1, P2))) + ' mm';
    V('TEST|' + Title + Distance + '|' + Rule.Name + '|' + BoolToStr(Wanted, True) + '|' + BoolToStr(Found, True) + '|' + Verdict);
  Except
    V('TEST|' + Title + '|error ' + ExceptionMessage + '||FAIL');
  End;
End;

Function FirstPad(Board : IPCB_Board; Designator : String; Plated : Boolean; Name : String) : IPCB_Pad;
{ The first pad of a component that is copper (Plated) or a non-plated hole, with the given name if any. }
Var
  Comp : IPCB_Component;
  Iterator : IPCB_GroupIterator;
  Pad : IPCB_Pad;
Begin
  Result := Nil;
  Comp := Board.GetPcbComponentByRefDes(Designator);
  If Comp = Nil Then Exit;
  Iterator := Comp.GroupIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(ePadObject));
  Pad := Iterator.FirstPCBObject;
  While (Pad <> Nil) And (Result = Nil) Do
  Begin
    If ((Pad.HoleSize > 0) And Not Pad.Plated) <> Plated Then
      If (Name = '') Or (Pad.Name = Name) Then Result := Pad;
    Pad := Iterator.NextPCBObject;
  End;
  Comp.GroupIterator_Destroy(Iterator);
End;

Procedure TestPadGap(Board : IPCB_Board; Title, Designator : String; Gap, Width : TCoord; Net : IPCB_Net; Wanted : Boolean);
{ A track of Width above the first plated pad of Designator, Gap from the pad's upper edge. }
Var
  Pad : IPCB_Pad;
  Rect : TCoordRect;
  Track : IPCB_Track;
Begin
  Pad := FirstPad(Board, Designator, True, '');
  If Pad = Nil Then
  Begin
    V('TEST|' + Title + '|no pad on ' + Designator + '||FAIL');
    Exit;
  End;
  Rect := Pad.BoundingRectangle;
  Track := ProbeTrack(Board, Rect.Left, Rect.Top + Gap + Width Div 2, Rect.Right, Rect.Top + Gap + Width Div 2, Width, Net);
  Expect(Board, Title + ' (' + Designator + '-' + Pad.Name + ')', Track, Pad, eRule_Clearance, Wanted);
End;

Procedure RuleTests(Board : IPCB_Board);
Var
  DefaultNet, OtherDefaultNet, SupplyNet : IPCB_Net;
  PX, PY, W, EdgeY, MidX : TCoord;
  A, B : IPCB_Track;
  Hole, Peg, Shell : IPCB_Pad;
  Via1, Via2 : IPCB_Via;
  Iterator : IPCB_BoardIterator;
  KeepOut : IPCB_Region;
  Rect : TCoordRect;
  I : Integer;
Begin
  DefaultNet := ExistingNet(Board, FirstClassNet('Default'));
  SupplyNet := ExistingNet(Board, FirstClassNet('Supply'));
  OtherDefaultNet := PCBServer.PCBObjectFactory(eNetObject, eNoDimension, eCreate_Default);
  OtherDefaultNet.Name := 'VERIFICATION_PROBE';
  Board.AddPCBObject(OtherDefaultNet);
  Probes.Add(OtherDefaultNet);
  V('PROBE NETS|' + DefaultNet.Name + '|' + SupplyNet.Name);
  Rect := Board.BoardOutline.BoundingRectangle;
  PX := Rect.Right + MMsToCoord(20);
  PY := Rect.Bottom + MMsToCoord(5);
  W := MMsToCoord(0.15);

  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(5), PY, W, DefaultNet);
  B := ProbeTrack(Board, PX, PY + W + MMsToCoord(0.14), PX + MMsToCoord(5), PY + W + MMsToCoord(0.14), W, OtherDefaultNet);
  Expect(Board, 'clearance Default to Default 0.14 mm', A, B, eRule_Clearance, True);
  B.MoveByXY(0, MMsToCoord(0.02));
  Expect(Board, 'clearance Default to Default 0.16 mm', A, B, eRule_Clearance, False);

  PY := PY + MMsToCoord(3);
  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(5), PY, MMsToCoord(0.5), SupplyNet);
  B := ProbeTrack(Board, PX, PY + MMsToCoord(0.25 + 0.075 + 0.18), PX + MMsToCoord(5), PY + MMsToCoord(0.25 + 0.075 + 0.18), W, DefaultNet);
  Expect(Board, 'clearance Supply to Default 0.18 mm', A, B, eRule_Clearance, True);
  B.MoveByXY(0, MMsToCoord(0.03));
  Expect(Board, 'clearance Supply to Default 0.21 mm', A, B, eRule_Clearance, False);

  PY := PY + MMsToCoord(3);
  Hole := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
  Hole.X := PX; Hole.Y := PY;
  Hole.Layer := eMultiLayer; Hole.HoleSize := MMsToCoord(1);
  Hole.TopXSize := MMsToCoord(1); Hole.TopYSize := MMsToCoord(1);
  Hole.MidXSize := MMsToCoord(1); Hole.MidYSize := MMsToCoord(1);
  Hole.BotXSize := MMsToCoord(1); Hole.BotYSize := MMsToCoord(1);
  Hole.Plated := False;
  Board.AddPCBObject(Hole);
  Probes.Add(Hole);
  A := ProbeTrack(Board, PX - MMsToCoord(3), PY + MMsToCoord(0.5 + 0.18) + W Div 2, PX + MMsToCoord(3), PY + MMsToCoord(0.5 + 0.18) + W Div 2, W, DefaultNet);
  Expect(Board, 'track to non-plated hole 0.18 mm', A, Hole, eRule_Clearance, True);
  A.MoveByXY(0, MMsToCoord(0.04));
  Expect(Board, 'track to non-plated hole 0.22 mm', A, Hole, eRule_Clearance, False);

  Peg := FirstPad(Board, 'J2', False, '');
  Shell := FirstPad(Board, 'J2', True, 'B1');
  If (Peg <> Nil) And (Shell <> Nil) Then
    Expect(Board, 'J2 locating hole to its own pad B1', Peg, Shell, eRule_Clearance, False)
  Else
    V('TEST|J2 locating hole to its own pad|pads not found||FAIL');

  TestPadGap(Board, 'fine-pitch pad 0.12 mm', 'U5', MMsToCoord(0.12), W, OtherDefaultNet, False);
  TestPadGap(Board, 'fine-pitch pad 0.08 mm', 'U5', MMsToCoord(0.08), W, OtherDefaultNet, True);
  TestPadGap(Board, 'other pad 0.12 mm', 'C1', MMsToCoord(0.12), W, OtherDefaultNet, True);

  PY := PY + MMsToCoord(3);
  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(5), PY, MMsToCoord(0.12), DefaultNet);
  Expect(Board, 'width Default 0.12 mm, 5 mm long', A, Nil, eRule_MaxMinWidth, True);
  A.Width := MMsToCoord(0.15);
  Expect(Board, 'width Default 0.15 mm, 5 mm long', A, Nil, eRule_MaxMinWidth, False);
  PY := PY + MMsToCoord(1);
  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(5), PY, MMsToCoord(0.3), SupplyNet);
  Expect(Board, 'width Supply 0.30 mm, 5 mm long', A, Nil, eRule_MaxMinWidth, True);
  A.Width := MMsToCoord(0.5);
  Expect(Board, 'width Supply 0.50 mm, 5 mm long', A, Nil, eRule_MaxMinWidth, False);
  PY := PY + MMsToCoord(1);
  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(0.5), PY, MMsToCoord(0.3), SupplyNet);
  Expect(Board, 'width Supply 0.30 mm, 0.5 mm neck-down', A, Nil, eRule_MaxMinWidth, False);
  Try
    Board.DisplayUnit := eImperial;
    Expect(Board, 'width Supply 0.30 mm, 0.5 mm neck-down, imperial display', A, Nil, eRule_MaxMinWidth, False);
    Board.DisplayUnit := eMetric;
  Except
    V('TEST|display unit|error ' + ExceptionMessage + '||FAIL');
  End;
  PY := PY + MMsToCoord(1);
  A := ProbeTrack(Board, PX, PY, PX + MMsToCoord(5), PY, MMsToCoord(0.25), SupplyNet);
  A.Moveable := False;
  Expect(Board, 'width Supply 0.25 mm, 5 mm long, locked', A, Nil, eRule_MaxMinWidth, False);

  PY := PY + MMsToCoord(3);
  Via1 := ProbeVia(Board, PX, PY, MMsToCoord(0.45), MMsToCoord(0.25), DefaultNet);
  Expect(Board, 'via 0.45/0.25 mm', Via1, Nil, eRule_RoutingViaStyle, True);
  Via1.Size := MMsToCoord(0.6); Via1.HoleSize := MMsToCoord(0.3);
  Expect(Board, 'via 0.60/0.30 mm', Via1, Nil, eRule_RoutingViaStyle, False);
  Via1.Size := MMsToCoord(0.5);
  Expect(Board, 'annular ring of a 0.50/0.30 mm via', Via1, Nil, eRule_MinimumAnnularRing, True);
  Via1.Size := MMsToCoord(0.6);
  Expect(Board, 'annular ring of a 0.60/0.30 mm via', Via1, Nil, eRule_MinimumAnnularRing, False);
  Via2 := ProbeVia(Board, PX + MMsToCoord(0.5), PY, MMsToCoord(0.6), MMsToCoord(0.3), DefaultNet);
  Expect(Board, 'hole to hole 0.20 mm', Via1, Via2, eRule_HoleToHoleClearance, True);
  Via2.MoveByXY(MMsToCoord(0.1), 0);
  Expect(Board, 'hole to hole 0.30 mm', Via1, Via2, eRule_HoleToHoleClearance, False);

  EdgeY := Rect.Bottom;
  MidX := (Rect.Left + Rect.Right) Div 2;
  A := ProbeTrack(Board, MidX - MMsToCoord(1), EdgeY + MMsToCoord(0.25) + W Div 2, MidX + MMsToCoord(1), EdgeY + MMsToCoord(0.25) + W Div 2, W, DefaultNet);
  Expect(Board, 'board edge 0.25 mm', A, Nil, eRule_BoardOutlineClearance, True);
  A.MoveByXY(0, MMsToCoord(0.1));
  Expect(Board, 'board edge 0.35 mm', A, Nil, eRule_BoardOutlineClearance, False);

  KeepOut := Nil;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eRegionObject));
  Iterator.AddFilter_LayerSet(MkSet(eKeepOutLayer));
  Iterator.AddFilter_Method(eProcessAll);
  KeepOut := Iterator.FirstPCBObject;
  Board.BoardIterator_Destroy(Iterator);
  If KeepOut <> Nil Then
  Begin
    Rect := KeepOut.BoundingRectangle;
    MidX := (Rect.Left + Rect.Right) Div 2;
    EdgeY := (Rect.Bottom + Rect.Top) Div 2;
    A := ProbeTrack(Board, MidX - MMsToCoord(0.5), EdgeY, MidX + MMsToCoord(0.5), EdgeY, W, DefaultNet);
    Expect(Board, 'track inside a keep-out on every layer', A, KeepOut, eRule_Clearance, True);
    A.Layer := eMidLayer1;
    Expect(Board, 'track on MID1 inside a keep-out on every layer', A, KeepOut, eRule_Clearance, True);
  End
  Else
    V('TEST|keep-out|no keep-out region||FAIL');

  For I := Probes.Count - 1 DownTo 0 Do Board.RemovePCBObject(Probes[I]);
  V('PROBES REMOVED|' + IntToStr(Probes.Count));
End;

Procedure VerifyBoard(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  Prim : IPCB_Primitive;
  Rule : IPCB_Rule;
  LayerObject : IPCB_LayerObject_V7;
  Counts : TStringList;
  I, Expected, Locked, Total, Connections : Integer;
  Restrictions, Net : String;
Begin
  Report := TStringList.Create;
  Probes := TInterfaceList.Create;
  Ox := Board.XOrigin;
  Oy := Board.YOrigin;

  LayerObject := Board.LayerStack_V7.FirstLayer;
  I := 0;
  While LayerObject <> Nil Do
  Begin
    I := I + 1;
    Net := '';
    Try Net := LayerObject.NetName; Except End;
    V('LAYER|' + IntToStr(I) + '|' + Layer2String(LayerObject.LayerID) + '|' + LayerObject.Name + '|' + Net);
    LayerObject := Board.LayerStack_V7.NextLayer(LayerObject);
  End;

  Counts := TStringList.Create;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eSplitPlaneObject, eRegionObject, eConnectionObject, eTrackObject, eArcObject, eViaObject, eRuleObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Prim := Iterator.FirstPCBObject;
  Locked := 0; Total := 0; Connections := 0;
  While Prim <> Nil Do
  Begin
    If Prim.ObjectId = eRuleObject Then
    Begin
      Rule := Prim;
      V('RULE|' + Rule.Name + '|' + IntToStr(Rule.RuleKind) + '|' + IntToStr(Rule.Priority) + '|' + BoolToStr(Rule.Enabled, True)
        + '|' + Rule.Scope1Expression + '|' + Rule.Scope2Expression + '|' + Rule.Descriptor);
    End
    Else If Prim.ObjectId = eSplitPlaneObject Then
    Begin
      Net := '';
      If Prim.Net <> Nil Then Net := Prim.Net.Name;
      V('SPLIT PLANE|' + Layer2String(Prim.Layer) + '|' + Net);
    End
    Else If Prim.ObjectId = eConnectionObject Then
      Connections := Connections + 1
    Else If Prim.ObjectId = eRegionObject Then
    Begin
      If Prim.IsKeepout Then
      Begin
        Restrictions := '';
        If InSet(eKeepout_Track, Prim.GetState_KeepoutRestrictions) Then Restrictions := Restrictions + ' tracks';
        If InSet(eKeepout_Via, Prim.GetState_KeepoutRestrictions) Then Restrictions := Restrictions + ' vias';
        If InSet(eKeepout_Copper, Prim.GetState_KeepoutRestrictions) Then Restrictions := Restrictions + ' copper';
        Counts.Add('KEEPOUT|' + Layer2String(Prim.Layer) + '|' + Restrictions);
      End
      Else If (Not Prim.InComponent) And (Prim.Layer >= eInternalPlane1) And (Prim.Layer <= eInternalPlane16) Then
        Counts.Add('PLANE VOID|' + Layer2String(Prim.Layer) + '|');
    End
    Else If Not Prim.InComponent Then
    Begin
      If (Prim.ObjectId = eViaObject) Or (Prim.Layer < eInternalPlane1) Or (Prim.Layer > eInternalPlane16) Then
      Begin
        Total := Total + 1;
        If Not Prim.Moveable Then Locked := Locked + 1;
      End;
    End;
    Prim := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
  Counts.Sort;
  For I := 0 To Counts.Count - 1 Do
    If (I = 0) Or (Counts[I] <> Counts[I - 1]) Then
    Begin
      Expected := 0;
      While (I + Expected < Counts.Count) And (Counts[I + Expected] = Counts[I]) Do Expected := Expected + 1;
      V(Counts[I] + '|' + IntToStr(Expected));
    End;
  Expected := 0;
  For I := 0 To Data.Count - 1 Do
  Begin
    If (Copy(Data[I], 1, 6) <> 'TRACK|') And (Copy(Data[I], 1, 4) <> 'ARC|') And (Copy(Data[I], 1, 4) <> 'VIA|') Then Continue;
    If Copy(Data[I], Length(Data[I]) - 1, 2) = '|1' Then Expected := Expected + 1;
  End;
  V('LOCKED|' + IntToStr(Locked) + ' of ' + IntToStr(Total) + ' tracks, arcs and vias|exchange file marks ' + IntToStr(Expected));
  V('CONNECTIONS|' + IntToStr(Connections));
  RuleTests(Board);
End;

Procedure OpenProjectBoard;
{ Opens the project and its PCB, so that the output job finds the board. }
Var
  Doc : IServerDocument;
Begin
  ResetParameters;
  AddStringParameter('ObjectKind', 'Project');
  AddStringParameter('FileName', Settings.Values['Project']);
  RunProcess('WorkspaceManager:OpenObject');
  Doc := Client.OpenDocument('PCB', Settings.Values['Output'] + 'DigitalStethoscope.PcbDoc');
  Client.ShowDocument(Doc);
  L('opened ' + Settings.Values['Output'] + 'DigitalStethoscope.PcbDoc');
End;

Procedure Run;
Var
  Stage, Output : String;
  Marker : TStringList;
Begin
  Log := TStringList.Create;
  Settings := TStringList.Create;
  Settings.LoadFromFile('%BUILD_SETTINGS%');
  Data := TStringList.Create;
  Fields := TStringList.Create;
  NetNames := TStringList.Create;
  NetObjects := TInterfaceList.Create;
  CompNames := TStringList.Create;
  CompObjects := TInterfaceList.Create;
  SignalLayers := TStringList.Create;
  PlaneLayers := TStringList.Create;
  SplitNets := TStringList.Create;
  SplitBoxes := TStringList.Create;
  Output := Settings.Values['Output'];
  ModelFolder := Settings.Values['Models'];
  Stage := Settings.Values['Stage'];
  L('start ' + Stage);
  Try
    Data.LoadFromFile(Settings.Values['Data']);
    L('records ' + IntToStr(Data.Count));
    If Pos('lib', Stage) > 0 Then BuildPcbLibrary(Output);
    FlushLog;
    If Pos('sch', Stage) > 0 Then BuildSchematics(Output);
    FlushLog;
    If Pos('pcb', Stage) > 0 Then BuildPcb(Output);
    FlushLog;
    If Pos('compile', Stage) > 0 Then CompileAndReport(Settings.Values['Project'], Settings.Values['Netlist']);
    FlushLog;
    If (Pos('verify', Stage) > 0) Or (Pos('drc', Stage) > 0) Then OpenProjectBoard;
    If Pos('verify', Stage) > 0 Then VerifyBoard(PCBServer.GetCurrentPCBBoard);
    FlushLog;
    If Pos('drc', Stage) > 0 Then RunOutputs(Settings.Values['OutJob'], 'Reports');
    FlushLog;
    If Pos('outputs', Stage) > 0 Then
    Begin
      RunOutputs(Settings.Values['OutJob'], 'Reports');
      RunOutputs(Settings.Values['OutJob'], 'Fabrication');
      RunOutputs(Settings.Values['OutJob'], 'Assembly');
      RunOutputs(Settings.Values['OutJob'], 'Documentation');
    End;
  Except
    L('fatal: ' + ExceptionMessage);
  End;
  L('done');
  FlushLog;
  Marker := TStringList.Create;
  Marker.Add('done');
  Marker.SaveToFile(Settings.Values['Done']);
End;
