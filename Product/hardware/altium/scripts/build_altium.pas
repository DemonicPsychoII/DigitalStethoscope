{ Builds the DigitalStethoscope Altium project from the exchange file written by
  Product/hardware/kicad/generator/altium_export.py.

  Run from a command line (Altium Designer must not be running):
    X2.EXE -RScriptingSystem:RunScriptFile(FileName=<this file>|ProcName=Run)

  The script reads build_settings.txt next to the exchange file (one key=value per line: Data, Output,
  Project, Log, Done, Stage) and writes the libraries, the schematics and the PCB, then compiles the
  project, writes the compiled netlist, runs the output job and writes the marker file Done. }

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

Function LayerOf(Name : String) : TLayer;
Begin
  Result := eTopLayer;
  If Name = 'TOP' Then Result := eTopLayer
  Else If Name = 'BOTTOM' Then Result := eBottomLayer
  Else If Name = 'MID1' Then Result := eMidLayer1
  Else If Name = 'MID2' Then Result := eMidLayer2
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
  Else If Name = 'MULTI' Then Result := eMultiLayer;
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
  hole width, hole length, slot rotation, plated, paste, mask }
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

Procedure RegisterPrimitive(Board : IPCB_Board; Obj : IPCB_Primitive);
Begin
  Try
    PCBServer.SendMessageToRobots(Board.I_ObjectAddress, c_Broadcast, PCBM_BoardRegisteration, Obj.I_ObjectAddress);
  Except
  End;
End;

Procedure AddTrack(Owner : IPCB_Group; Board : IPCB_Board; LayerName : String; X1, Y1, X2, Y2, W : TCoord; NetName : String);
Var
  Track : IPCB_Track;
Begin
  Track := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
  Track.X1 := X1; Track.Y1 := Y1; Track.X2 := X2; Track.Y2 := Y2;
  Track.Width := W;
  Track.Layer := LayerOf(LayerName);
  If NetName <> '' Then Track.Net := FindNet(Board, NetName);
  If Owner = Nil Then Board.AddPCBObject(Track) Else Begin Owner.AddPCBObject(Track); RegisterPrimitive(Board, Track); End;
End;

Procedure AddArc(Owner : IPCB_Group; Board : IPCB_Board; LayerName : String; CX, CY, R : TCoord; A1, A2 : Double; W : TCoord; NetName : String);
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

Procedure AddClearanceRule(Board : IPCB_Board; Name, Scope1, Scope2 : String; Gap : TCoord);
Var
  Rule : IPCB_ClearanceConstraint;
Begin
  Try
    Rule := PCBServer.PCBRuleFactory(eRule_Clearance);
    Rule.Name := Name;
    Rule.Scope1Expression := Scope1;
    Rule.Scope2Expression := Scope2;
    Rule.Gap := Gap;
    AddRule(Board, Rule);
  Except
    L('rule ' + Name + ': ' + ExceptionMessage);
  End;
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
  Try
    Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth);
    Rule.Name := 'MicrophoneRingWidth';
    Rule.Scope1Expression := 'InComponent(''U10'')';
    Rule.MinWidth[eTopLayer] := MMsToCoord(0.1);
    Rule.MaxWidth[eTopLayer] := MMsToCoord(2);
    Rule.FavoredWidth[eTopLayer] := MMsToCoord(0.3);
    AddRule(Board, Rule);
  Except
    L('rule MicrophoneRingWidth: ' + ExceptionMessage);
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
Var
  N : String;
Begin
  N := Rule.Name;
  If N = 'Clearance' Then
  Begin
    Try
      Rule.Gap := MMsToCoord(0.15);
      Rule.Scope1Expression := '(Not IsKeepOut) And (Not InComponent(''J2'')) And (Not InComponent(''U10''))';
      Rule.Scope2Expression := 'Not IsKeepOut';
      L(N + ' set: ' + Rule.Descriptor);
    Except
      L('clearance: ' + ExceptionMessage);
    End;
  End
  Else If N = 'Width' Then
  Begin
    Try Rule.Scope1Expression := 'Not InComponent(''U10'')'; Except L('width scope: ' + ExceptionMessage); End;
    Try Rule.MinWidth[eTopLayer] := MMsToCoord(0.15); Rule.MinWidth[eBottomLayer] := MMsToCoord(0.15); Rule.MinWidth[eMidLayer1] := MMsToCoord(0.15); Rule.MinWidth[eMidLayer2] := MMsToCoord(0.15); Except L('width min: ' + ExceptionMessage); End;
    Try Rule.MaxWidth[eTopLayer] := MMsToCoord(2); Rule.MaxWidth[eBottomLayer] := MMsToCoord(2); Rule.MaxWidth[eMidLayer1] := MMsToCoord(2); Rule.MaxWidth[eMidLayer2] := MMsToCoord(2); Except L('width max: ' + ExceptionMessage); End;
    Try Rule.FavoredWidth[eTopLayer] := MMsToCoord(0.2); Rule.FavoredWidth[eBottomLayer] := MMsToCoord(0.2); Rule.FavoredWidth[eMidLayer1] := MMsToCoord(0.2); Rule.FavoredWidth[eMidLayer2] := MMsToCoord(0.2); Except L('width favored: ' + ExceptionMessage); End;
  End
  Else If N = 'RoutingVias' Then
  Begin
    Try Rule.MinWidth := MMsToCoord(0.5); Rule.PreferedWidth := MMsToCoord(0.6); Rule.MaxWidth := MMsToCoord(0.8); Except L('via width: ' + ExceptionMessage); End;
    Try Rule.MinHoleWidth := MMsToCoord(0.3); Rule.PreferedHoleWidth := MMsToCoord(0.3); Rule.MaxHoleWidth := MMsToCoord(0.5); Except L('via hole: ' + ExceptionMessage); End;
  End
  Else If N = 'HoleSize' Then Begin Try Rule.MinLimit := MMsToCoord(0.3); Rule.MaxLimit := MMsToCoord(3.0); Except L('hole size: ' + ExceptionMessage); End; End
  Else If N = 'HoleToHoleClearance' Then Begin Try Rule.Gap := MMsToCoord(0.25); Except L('hole to hole: ' + ExceptionMessage); End; End
  Else If N = 'SilkToSolderMaskClearance' Then SetDistance(Rule, N, MMsToCoord(0.15))
  Else If N = 'SilkToSilkClearance' Then SetDistance(Rule, N, MMsToCoord(0.1))
  Else If N = 'MinimumSolderMaskSliver' Then
  Begin
    SetDistance(Rule, N, MMsToCoord(0.1));
    Try Rule.Scope1Expression := 'Not InComponent(''U10'')'; Except L(N + ' scope: ' + ExceptionMessage); End;
  End
  Else If N = 'SolderMaskExpansion' Then SetDistance(Rule, N, 0)
  Else If N = 'PlaneClearance' Then Begin Try Rule.Clearance := MMsToCoord(0.25); Except L('plane clearance: ' + ExceptionMessage); End; End
  Else If N = 'MinimumAnnularRing' Then Begin Try Rule.Minimum := MMsToCoord(0.1); Except L('annular: ' + ExceptionMessage); End; End;
End;

Procedure ConfigureRules(Board : IPCB_Board);
Var
  Iterator : IPCB_BoardIterator;
  Rule : IPCB_Rule;
Begin
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eRuleObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Rule := Iterator.FirstPCBObject;
  While Rule <> Nil Do
  Begin
    L('rule ' + Rule.Name);
    TryRule(Rule, Rule.Name);
    Rule := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
End;

Procedure ConfigureLayers(Board : IPCB_Board);
{ Four copper layers: In1 carries the GND pour as a polygon, so isolated pieces are removed as in the
  KiCad fill; In2 carries signals and the 3V3 pour. }
Var
  Stack : Variant;
Begin
  Try
    Stack := Board.LayerStack_V7;
    Stack.InsertLayer(eMidLayer1);
    Stack.InsertLayer(eMidLayer2);
    L('layers inserted');
  Except
    L('layer insert: ' + ExceptionMessage);
  End;
  Try
    Board.LayerStack_V7.LayerObject_V7[eMidLayer1].Name := 'GND';
    Board.LayerStack_V7.LayerObject_V7[eMidLayer2].Name := '3V3 and signals';
  Except
  End;
  Try
    Board.LayerIsDisplayed[eMechanical13] := True;
    Board.LayerIsDisplayed[eMechanical15] := True;
  Except
  End;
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
  places the designator where the KiCad silkscreen has it: fields 12 board-only, 13 visible,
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
  Region : IPCB_Region;
  Outline : TStringList;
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
          If F(18) <> '' Then Obj.Net := FindNet(Board, F(18));
          Comp.AddPCBObject(Obj);
        End
        Else If Kind = 'CTRACK' Then AddTrack(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), Ox + CC(5), Oy + CC(6), CC(7), '')
        Else If Kind = 'CARC' Then AddArc(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), CC(5), AA(6), AA(7), CC(8), F(9))
        Else If Kind = 'CFILLCIRCLE' Then AddArc(Comp, Board, F(2), Ox + CC(3), Oy + CC(4), CC(5) Div 2, 0, 360, CC(5), '')
        Else If Kind = 'CREGION' Then
        Begin
          Obj := MakeRegion(3, Ox, Oy);
          Obj.Layer := LayerOf(F(2));
          Comp.AddPCBObject(Obj);
          RegisterPrimitive(Board, Obj);
        End
        Else If Kind = 'CBODY' Then
          AddBody(Comp, F(2), AA(3), AA(4), AA(5), CC(6), -CC(7), CC(8), F(9) = '1', Comp.X, Comp.Y);
      End
      Else If Kind = 'TRACK' Then AddTrack(Nil, Board, F(1), Ox + CC(2), Oy + CC(3), Ox + CC(4), Oy + CC(5), CC(6), F(7))
      Else If Kind = 'ARC' Then AddArc(Nil, Board, F(1), Ox + CC(2), Oy + CC(3), CC(4), AA(5), AA(6), CC(7), F(8))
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
      Else If (Kind = 'KEEPOUT') And ((F(3) = '1') Or (F(4) = '1')) Then
      Begin
        Region := MakeRegion(7, Ox, Oy);
        If F(2) = 'ALL' Then Region.Layer := eKeepOutLayer Else Region.Layer := LayerOf(F(2));
        Region.IsKeepout := True;
        Try
          If F(3) = '1' Then
            Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via, eKeepout_Track, eKeepout_Copper))
          Else
            Region.SetState_KeepoutRestrictions(MkSet(eKeepout_Via));
        Except
        End;
        Board.AddPCBObject(Region);
      End
      Else If Kind = 'POLY' Then
      Begin
        If Not MakePolygon(Board, 1) Then PolygonsOk := False;
      End;
    Except
      L('board line ' + IntToStr(I) + ' ' + Kind + ': ' + ExceptionMessage);
    End;
  End;
  FinishComponent(Board);
  PCBServer.PostProcess;
  { Keep-out regions mark mechanical areas (bosses, seal land); copper may come up to their edge. }
  AddClearanceRule(Board, 'KeepOutEdges', 'IsKeepOut', 'All', 0);
  { GCT's USB4105 land pattern puts its locating holes 0.14 mm from the shell pads. }
  AddClearanceRule(Board, 'UsbReceptacleLandPattern', 'InComponent(''J2'')', 'InComponent(''J2'')', MMsToCoord(0.12));
  { TDK's ICS-43434 land pattern puts the ring land 0.11 mm from the 0.8 mm sound hole. }
  AddClearanceRule(Board, 'MicrophoneSoundHole', 'InComponent(''U10'')', 'InComponent(''U10'')', MMsToCoord(0.1));
  AddMicrophoneRules(Board);
  RepourPolygons(Board);
  L('components ' + IntToStr(CompNames.Count) + ', nets ' + IntToStr(NetNames.Count));
  ReportPads(Board);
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
